import json
import math
from pathlib import Path

import pytest
import torch
from torch.nn import functional as F

from minilm.data import sha256
from minilm.model import CausalSelfAttention, DecoderLM, ModelConfig, next_token_loss
from minilm.tokenizer import SPECIAL_IDS, ByteBPE
from minilm.training_input import read_approved_training_input


PROJECT = Path(__file__).resolve().parents[1]
SETTINGS = json.loads((PROJECT / "configs/l1.json").read_bytes())
SMALL = ModelConfig(vocab_size=37, context_length=8, width=16, heads=4, layers=2, ffn_width=32)
ATOL, RTOL = 1e-5, 1e-4


def seeded_model(config: ModelConfig) -> DecoderLM:
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(SETTINGS["seed"])
        return DecoderLM(config)


def test_l1_cpu_causality():
    model = seeded_model(SMALL)
    ids = torch.tensor([[1, 3, 5, 7, 9, 11]])
    changed = torch.tensor([[1, 3, 5, 8, 10, 12]])
    with torch.inference_mode():
        before, after = model(ids), model(changed)
    torch.testing.assert_close(before[:, :3], after[:, :3], atol=0, rtol=0)
    assert not torch.equal(before[:, 3:], after[:, 3:])


def test_l1_cpu_attention_reference():
    layer = seeded_model(SMALL).blocks[0].attention
    x = torch.arange(2 * 4 * SMALL.width, dtype=torch.float32).view(2, 4, SMALL.width) / 64 - 1
    allowed = torch.tensor([
        [[1, 0, 0, 0], [1, 1, 0, 0], [1, 1, 1, 0], [1, 1, 1, 1]],
        [[1, 0, 0, 0], [0, 1, 0, 0], [0, 1, 1, 0], [0, 1, 1, 1]],
    ], dtype=torch.bool)[:, None]

    def heads(projection):
        return projection.unflatten(-1, (4, 4)).transpose(1, 2)

    with torch.inference_mode():
        query, key, value = layer.qkv(x).chunk(3, dim=-1)
        result = F.scaled_dot_product_attention(heads(query), heads(key), heads(value), attn_mask=allowed)
        expected = layer.out(result.transpose(1, 2).flatten(2))
        actual = layer(x, allowed)
        unmasked = layer(x, torch.ones_like(allowed))
    torch.testing.assert_close(actual, expected, atol=ATOL, rtol=RTOL)
    assert not torch.allclose(unmasked, expected, atol=ATOL, rtol=RTOL)
    print(f"L1-CPU-ATTENTION max_abs={(actual - expected).abs().max().item():.9g}")


def test_l1_cpu_padding_and_positions():
    model = seeded_model(SMALL)
    plain = torch.tensor([[1, 6, 6, 8]])
    mixed = torch.tensor([[28, 1, 6, 29, 6, 8], [3, 4, 5, 6, 7, 8]])
    valid = torch.tensor([[False, True, True, False, True, True], [False] * 6])
    with torch.inference_mode():
        expected = model(plain)
        actual = model(mixed, valid)
    assert actual.shape == (2, 6, SMALL.vocab_size)
    torch.testing.assert_close(actual[0, valid[0]], expected[0], atol=ATOL, rtol=RTOL)
    assert torch.equal(actual[~valid], torch.zeros_like(actual[~valid]))
    assert not torch.equal(expected[0, 1], expected[0, 2])


def test_l1_cpu_next_token_loss_uses_only_valid_pairs():
    ids = torch.tensor([[0, 2, 1, 2, 0], [2, 1, 2, 0, 1]])
    valid = torch.tensor([[True, True, False, True, True], [False, True, True, False, False]])
    logits = torch.zeros(2, 5, 3)
    logits[0, 0, 2] = 2
    logits[0, 3, 0] = 1
    logits[1, 1, 2] = -1
    logits.requires_grad_()
    result = next_token_loss(logits, ids, valid)
    expected = sum(math.log(2 + math.exp(score)) - score for score in (2, 1, -1))
    assert result.tokens == 3
    assert result.total.item() == pytest.approx(expected, abs=1e-6)
    assert result.mean.item() == pytest.approx(expected / 3, abs=1e-6)
    result.mean.backward()
    effective = torch.tensor([[True, False, False, True, False], [False, True, False, False, False]])
    torch.testing.assert_close(logits.grad[~effective], torch.zeros_like(logits.grad[~effective]), atol=0, rtol=0)


@pytest.mark.parametrize("dtype", [torch.float32, torch.float16, torch.bfloat16])
def test_l2_cpu_loss_excludes_nonfinite_padding(dtype):
    ids = torch.tensor([[1, 2, -100, 1]])
    valid = torch.tensor([[True, True, False, True]])
    logits = torch.tensor(
        [[[5.0, 1.0, -3.0], [float("nan")] * 3, [float("inf")] * 3, [float("nan")] * 3]],
        dtype=dtype, requires_grad=True,
    )
    loss = next_token_loss(logits, ids, valid)
    expected = F.cross_entropy(logits[0, :1].float(), ids[0, 1:2])
    assert loss.tokens == 1 and loss.total.dtype == torch.float32
    torch.testing.assert_close(loss.total, expected, atol=ATOL, rtol=RTOL)
    torch.testing.assert_close(loss.mean, loss.total, atol=0, rtol=0)
    loss.mean.backward()
    assert torch.isfinite(logits.grad).all()
    assert torch.count_nonzero(logits.grad[:, :1]).item() > 0
    assert torch.count_nonzero(logits.grad[:, 1:]).item() == 0


@pytest.mark.parametrize("target", [-1, 3])
def test_l2_cpu_loss_rejects_out_of_vocabulary_target(target):
    with pytest.raises(RuntimeError, match="out of bounds"):
        next_token_loss(torch.zeros(1, 2, 3), torch.tensor([[0, target]]))


def test_l2_cpu_loss_rejects_nonadjacent_targets():
    with pytest.raises(ValueError, match="no valid next-token targets"):
        next_token_loss(
            torch.zeros(1, 3, 3), torch.tensor([[0, 1, 2]]), torch.tensor([[True, False, True]]),
        )


@pytest.mark.parametrize("length", [1, 3])
def test_l1_cpu_loss_rejects_empty_denominator(length):
    ids = torch.zeros(1, length, dtype=torch.long)
    valid = torch.zeros_like(ids, dtype=torch.bool) if length > 1 else None
    with pytest.raises(ValueError, match="no valid next-token targets"):
        next_token_loss(torch.zeros(1, length, SMALL.vocab_size), ids, valid)


def test_l1_cpu_input_contract_and_context():
    model = seeded_model(SMALL)
    with pytest.raises(ValueError, match="divisible"):
        ModelConfig(37, 8, 17, 4, 2, 32)
    with pytest.raises(ValueError, match="torch.long"):
        model(torch.ones(1, 8))
    with pytest.raises(ValueError, match="boolean mask"):
        model(torch.ones(1, 8, dtype=torch.long), torch.ones(1, 8))
    with pytest.raises(ValueError, match="exceeds context"):
        model(torch.ones(1, 9, dtype=torch.long))
    with torch.inference_mode():
        assert model(torch.ones(1, 8, dtype=torch.long)).shape == (1, 8, 37)


def test_l1_cpu_parameter_count_and_tied_projection():
    model = seeded_model(ModelConfig(**SETTINGS["model"]))
    parameters = tuple(model.parameters())
    assert len({parameter.untyped_storage().data_ptr() for parameter in parameters}) == len(parameters)
    # (1419 + 256) * 256 embeddings, six blocks of 789760, final LayerNorm 512.
    assert sum(parameter.numel() for parameter in parameters) == 5_167_872
    model(torch.tensor([[1, 2]])).select(-1, 7).sum().backward()
    assert torch.count_nonzero(model.token_embedding.weight.grad[7]).item() > 0
    print("L1-CPU-PARAMETERS unique_elements=5167872")


def test_l1_cpu_fixed_train_overfit():
    config = ModelConfig(**SETTINGS["model"])
    fixture = SETTINGS["cpu_overfit"]
    approved = read_approved_training_input(PROJECT / "data/l0-v1/train/documents.jsonl")

    raw_tokenizer = (PROJECT / "artifacts/l0-tokenizer-v1.json").read_bytes()
    tokenizer_digest = sha256(raw_tokenizer)
    assert tokenizer_digest == SETTINGS["tokenizer_sha256"]
    tokenizer = ByteBPE.from_bytes(raw_tokenizer)
    assert tokenizer.vocab_size == config.vocab_size

    sequences = []
    for text in approved.texts[:fixture["sequences"]]:
        tokens = [SPECIAL_IDS["<bos>"], *tokenizer.encode(text), SPECIAL_IDS["<eos>"]]
        assert len(tokens) >= fixture["length"]
        sequences.append(tokens[:fixture["length"]])
    assert len(sequences) == fixture["sequences"] <= 32
    ids = torch.tensor(sequences)
    model = seeded_model(config)
    optimizer = torch.optim.AdamW(model.parameters(), lr=fixture["learning_rate"], weight_decay=0.0)
    with torch.no_grad():
        initial = next_token_loss(model(ids), ids).mean.item()
    for _ in range(fixture["steps"]):
        optimizer.zero_grad(set_to_none=True)
        loss = next_token_loss(model(ids), ids).mean
        assert torch.isfinite(loss)
        loss.backward()
        optimizer.step()
    with torch.no_grad():
        result = next_token_loss(model(ids), ids)
    final = result.mean.item()
    fixture_digest = sha256(json.dumps(sequences, separators=(",", ":")).encode())
    print(json.dumps({
        "id": "L1-CPU-OVERFIT",
        "manifest_sha256": approved.manifest_sha256,
        "train_sha256": approved.train_sha256,
        "tokenizer_sha256": tokenizer_digest,
        "fixture_sha256": fixture_digest,
        "sequence_count": len(sequences),
        "steps": fixture["steps"],
        "valid_targets": result.tokens,
        "initial_loss": initial,
        "final_loss": final,
        "ratio": final / initial,
    }, sort_keys=True))
    assert math.isfinite(final) and final <= initial * 0.5
