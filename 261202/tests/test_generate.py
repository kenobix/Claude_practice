import json
from pathlib import Path

import pytest
import torch

from minilm.evaluate import initial_model, tensor_fingerprint
from minilm.generate import BOS, EOS, PAD, KVCache, encode_prompts, generate_ids, generate_text, pack
from minilm.model import ModelConfig
from minilm.tokenizer import ByteBPE


SETTINGS = json.loads((Path(__file__).resolve().parents[1] / "configs/bench.json").read_bytes())
ATOL = SETTINGS["atol"]
RTOL = SETTINGS["rtol"]


@pytest.fixture
def model():
    return initial_model(ModelConfig(259, 8, 16, 4, 2, 32), 261204)


def controlled(model, *preferred_ids):
    """Zero attention/MLP and control which IDs outrank EOS at each position."""
    with torch.no_grad():
        for parameter in model.parameters():
            parameter.zero_()
        model.final_norm.weight.fill_(1)
        for axis, token in enumerate(preferred_ids):
            model.token_embedding.weight[token, axis] = 1
            model.token_embedding.weight[token, -1] = -1
            model.position_embedding.weight[axis, axis] = 8
            model.position_embedding.weight[axis, -1] = -8
    return model


def test_reference_bos_only_and_eos_does_not_leak_into_text(model):
    tokenizer = ByteBPE(())
    assert encode_prompts(tokenizer, [""]) == ((BOS,),)
    letter = tokenizer.encode("A")[0]
    run = generate_text(controlled(model, letter, EOS), tokenizer, [""], 4)
    row, = run.rows
    assert tokenizer.decode(row.token_ids) == "A"
    assert row.eos and row.stop == "eos"


def constant_tie(model):
    controlled(model)
    with torch.no_grad():
        for token in (PAD, BOS, 3, 4):
            model.token_embedding.weight[token, :2] = torch.tensor([1.0, -1.0])
        model.position_embedding.weight[:, :2] = torch.tensor([8.0, -8.0])
    return model


@pytest.mark.parametrize("use_cache", [False, True])
def test_ties_take_lowest_eligible_id_and_respect_limit(model, use_cache):
    run = generate_ids(constant_tie(model), [(BOS,)], 3, use_cache=use_cache)
    assert run.rows[0].token_ids == (3, 3, 3)
    assert run.rows[0].stop == "max_new_tokens"
    assert not run.rows[0].eos
    assert (run.cache_bytes > 0) == use_cache
    assert run.ttft_seconds is not None


@pytest.mark.parametrize("use_cache", [False, True])
def test_context_exact_truncated_and_zero_generation(model, use_cache):
    constant_tie(model)
    almost_full = (BOS, 3, 3, 3, 3, 3, 3)
    exact, truncated, full = (
        generate_ids(model, [row], limit, use_cache=use_cache).rows[0]
        for row, limit in ((almost_full, 1), (almost_full, 3), (almost_full + (3,), 3))
    )
    assert (exact.token_ids, exact.stop) == ((3,), "max_new_tokens")
    assert (truncated.token_ids, truncated.stop) == ((3,), "context")
    assert (full.token_ids, full.stop) == ((), "context")
    zero = generate_ids(model, [(BOS,)], 0, use_cache=use_cache)
    assert zero.rows[0].token_ids == () and zero.rows[0].stop == "max_new_tokens"
    assert zero.cache_bytes == 0 and zero.ttft_seconds is None


@pytest.mark.parametrize(("prompts", "limit"), [
    ([], 1), ([()], 1), ([(3,)], 1), ([(True,)], 1), ([(BOS, PAD)], 1),
    ([(BOS, EOS)], 1), ([(BOS, BOS)], 1), ([(BOS, 259)], 1),
    ([(BOS, -1)], 1), ([(BOS, 3.0)], 1), ([(BOS,)], -1), ([(BOS,)], True),
    ([(BOS, *([3] * 8))], 1),
])
def test_invalid_generation_input_is_rejected(model, prompts, limit):
    with pytest.raises(ValueError):
        generate_ids(model, prompts, limit)


def test_nonfinite_logits_are_rejected(model):
    with torch.no_grad():
        model.final_norm.bias.fill_(float("nan"))
    with pytest.raises(ValueError, match="non-finite"):
        generate_ids(model, [(BOS,)], 1)


def test_tokenizer_input_validation(model):
    with pytest.raises(ValueError, match="strings"):
        encode_prompts(ByteBPE(()), [17])
    with pytest.raises(ValueError, match="vocabulary sizes"):
        generate_text(model, ByteBPE(((3, 4),)), [""], 1)


def test_cache_logits_match_single_forward_for_every_position_with_padding(model):
    prompts = ((BOS, 4, 5, 6), (BOS,), (BOS, 7))
    suffixes = ((11, 12), (13,), (14, 15, 16))
    cache = KVCache(model, 3, 8)
    assert cache.allocated_bytes == 2 * 2 * 3 * 16 * 8 * 4
    ids, valid = pack(prompts)
    with torch.inference_mode():
        prefill = cache.prefill(ids, valid)
        assert not prefill[~valid].any()
        for i, (prompt, suffix) in enumerate(zip(prompts, suffixes, strict=True)):
            combined = torch.tensor([prompt + suffix])
            expected = model(combined)[0, :len(prompt)]
            torch.testing.assert_close(prefill[i, :len(prompt)], expected, atol=ATOL, rtol=RTOL)
        for step in range(3):
            next_ids = torch.tensor([suffix[step] if step < len(suffix) else PAD for suffix in suffixes])
            active = next_ids.ne(PAD)
            logits = cache.decode(next_ids, active)
            assert not logits[~active].any()
            for index in active.nonzero(as_tuple=True)[0].tolist():
                expected = model(torch.tensor([prompts[index] + suffixes[index][:step + 1]]))[0, -1]
                torch.testing.assert_close(logits[index], expected, atol=ATOL, rtol=RTOL)


@pytest.mark.parametrize("use_cache", [False, True])
def test_finished_row_does_not_change_other_rows_and_eos_is_independent(model, use_cache):
    controlled(model, EOS, 5, 6, EOS)
    prompts = ((BOS,), (BOS, 4), (BOS, 4, 4, 4, 4, 4, 4, 4))
    before = tensor_fingerprint(model.state_dict())
    mixed = generate_ids(model, prompts, 3, use_cache=use_cache).rows
    assert mixed == tuple(generate_ids(model, [prompt], 3).rows[0] for prompt in prompts)
    assert [(row.token_ids, row.stop) for row in mixed] == [((), "eos"), ((5, 6), "eos"), ((), "context")]
    assert before == tensor_fingerprint(model.state_dict())


def test_cache_state_capacity_and_reset_are_checked(model):
    with pytest.raises(ValueError, match="capacity"):
        KVCache(model, 2, 9)
    with pytest.raises(ValueError, match="batch size"):
        KVCache(model, 0, 3)
    cache = KVCache(model, 2, 3)
    ids, valid = pack(((BOS, 4, 5), (BOS,)))
    next_ids = torch.tensor([8, 9])
    both = torch.tensor([True, True])
    with pytest.raises(ValueError, match="requires prefill"):
        cache.decode(next_ids, both)
    with pytest.raises(ValueError, match="prefill exceeds cache capacity"):
        cache.prefill(*pack(((BOS, 4, 5, 6), (BOS,))))
    cache.prefill(ids, valid)
    with pytest.raises(ValueError, match="already has a prefill"):
        cache.prefill(ids, valid)
    with pytest.raises(ValueError, match="decode exceeds cache capacity"):
        cache.decode(next_ids, both)
    result = cache.decode(torch.tensor([PAD, 9]), torch.tensor([False, True]))
    with torch.inference_mode():
        torch.testing.assert_close(result[1], model(torch.tensor([[BOS, 9]]))[0, -1], atol=ATOL, rtol=RTOL)
    cache.reset()
    with pytest.raises(ValueError, match="requires prefill"):
        cache.decode(next_ids, both)
    new = pack(((BOS,), (BOS, 8)))
    fresh = KVCache(model, 2, 3).prefill(*new)
    assert torch.equal(cache.prefill(*new), fresh)


@pytest.mark.parametrize(("ids", "mask"), [
    ([[BOS, PAD, 4], [BOS, 4, PAD]], [[True, False, True], [True, True, False]]),
    ([[BOS, 8], [PAD, PAD]], [[True, True], [False, False]]),
    ([[BOS, 8], [BOS, PAD]], [[True, False], [True, False]]),
    ([[BOS, -1], [BOS, PAD]], [[True, True], [True, False]]),
])
def test_invalid_prefill_padding_and_ids_are_rejected(model, ids, mask):
    cache = KVCache(model, 2, 3)
    with pytest.raises(ValueError, match="padding|right-padded"):
        cache.prefill(torch.tensor(ids), torch.tensor(mask))


@pytest.mark.parametrize(("ids", "active"), [
    (torch.tensor([3]), torch.tensor([True])),
    (torch.tensor([3, 4]), torch.tensor([1, 1])),
    (torch.tensor([3, 4], dtype=torch.int32), torch.tensor([True, True])),
    (torch.tensor([PAD, PAD]), torch.tensor([False, False])),
    (torch.tensor([3, 4]), torch.tensor([True, False])),
])
def test_invalid_decode_inputs_are_rejected(model, ids, active):
    cache = KVCache(model, 2, 3)
    cache.prefill(*pack(((BOS,), (BOS,))))
    with pytest.raises(ValueError):
        cache.decode(ids, active)


def test_generation_refuses_training_mode_or_non_fp32_weights(model):
    model.train()
    with pytest.raises(ValueError, match="eval"):
        generate_ids(model, [(BOS,)], 1)
    model.eval().double()
    with pytest.raises(ValueError, match="FP32"):
        generate_ids(model, [(BOS,)], 1)


def test_small_full_context_has_no_effect_on_shorter_sibling(model):
    constant_tie(model)
    prompts = ((BOS, 3, 3, 3, 3, 3, 3), (BOS, 5))
    mixed = generate_ids(model, prompts, 4, use_cache=True).rows
    assert [(row.token_ids, row.stop) for row in mixed] == [((3,), "context"), ((3, 3, 3, 3), "max_new_tokens")]
    assert mixed == generate_ids(model, prompts, 4).rows


def test_position_check_rejects_a_logit_outside_fixed_tolerance(model, monkeypatch):
    from minilm.inference_bench import compare_positions

    prompts = ((BOS, 3), (BOS,))
    reference = generate_ids(model, prompts, 2).rows
    assert compare_positions(model, prompts, reference, SETTINGS)["positions"] >= 3
    original = KVCache.decode

    def altered(cache, ids, active):
        result = original(cache, ids, active).clone()
        result[active, 3] += 1
        return result

    monkeypatch.setattr(KVCache, "decode", altered)
    with pytest.raises(AssertionError, match="not close"):
        compare_positions(model, prompts, reference, SETTINGS)


@pytest.mark.parametrize("mask", [torch.tensor([[1, 1]]), torch.tensor([[True]])])
def test_prefill_mask_shape_and_type_are_checked(model, mask):
    with pytest.raises(ValueError, match="matching boolean mask"):
        KVCache(model, 1, 3).prefill(torch.tensor([[BOS, 3]]), mask)
