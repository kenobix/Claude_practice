"""Reproduce L4's CPU checks and benchmark with the frozen L3 model."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

import torch

from minilm.checkpoint import CheckpointStore
from minilm.data import json_line, sha256
from minilm.evaluate import (POLICY_SHA256, Budget, checked_bytes, fixed_examples,
                             initial_model, load_weights, resources, tensor_fingerprint)
from minilm.generate import BOS, EOS, PAD, KVCache, encode_prompts, generate_ids, pack
from minilm.model import ModelConfig
from minilm.tokenizer import BYTE_OFFSET, ByteBPE


PROJECT = Path(__file__).resolve().parents[2]
L3_FROZEN_SHA256 = "c6f7eb16562f18810fd796a493f3d3d7a9ec25c20f31127eff2772fd62794aab"
BENCH_SHA256 = "1dba55e960d0514817da9bd97d8c63c60104dcb14d7f15d74286183c88f467c8"
SELECTED = "step_1345"


def load_inference(args):
    policy = json.loads(checked_bytes(PROJECT / "configs/l3.json", POLICY_SHA256, "L3 policy"))
    frozen = json.loads(checked_bytes(args.l3_run / "frozen-test.json", L3_FROZEN_SHA256, "L3 freeze"))
    entry = policy["checkpoints"][SELECTED]
    if frozen["selected"] != SELECTED or frozen["selected_checkpoint"] != entry:
        raise ValueError("L3 selection differs")
    identity = frozen["identity"]
    if sys.version.split()[0] != identity["python"] or str(torch.__version__) != identity["torch"]:
        raise ValueError("expected the fixed G1 Python and PyTorch")
    inputs = identity["inputs"]
    model_raw = checked_bytes(PROJECT / "configs/l1.json", inputs["model_config"], "model settings")
    pilot_raw = checked_bytes(PROJECT / "configs/pilot.json", inputs["pilot_config"], "pilot settings")
    model_settings = json.loads(model_raw)
    signature = {"config": json.loads(pilot_raw), "model": model_settings["model"], "data": inputs,
                 "device": "cuda", "torch": str(torch.__version__)}
    tokenizer = ByteBPE.from_bytes(checked_bytes(
        PROJECT / "artifacts/l0-tokenizer-v1.json", inputs["tokenizer"], "Tokenizer",
    ))
    config = ModelConfig(**model_settings["model"])
    if tokenizer.vocab_size != config.vocab_size or model_settings["tokenizer_sha256"] != inputs["tokenizer"]:
        raise ValueError("Tokenizer and frozen model differ")
    model = initial_model(config, policy["initial_seed"])
    store = CheckpointStore(args.checkpoints)
    model.load_state_dict(load_weights(store, entry, signature), strict=True)
    weights_hash = tensor_fingerprint(model.state_dict())
    if weights_hash != frozen["fingerprints"][SELECTED]:
        raise ValueError("model weights differ from L3 freeze")
    return model, tokenizer, policy["generation"], weights_hash, store, entry


def check_preserved(model, weights_hash, store, entry):
    if tensor_fingerprint(model.state_dict()) != weights_hash:
        raise ValueError("generation changed model weights")
    if sha256(store.read(entry["generation"])) != entry["sha256"]:
        raise ValueError("checkpoint changed during generation")


@torch.inference_mode()
def compare_positions(model, prompts, generated, settings):
    """Compare all valid prompt and continuation positions to single full forwards."""
    complete = [prompt + row.token_ids for prompt, row in zip(prompts, generated, strict=True)]
    expected = [model(torch.tensor([row], dtype=torch.long, device="cpu"))[0] for row in complete]
    cache = KVCache(model, len(prompts), max(map(len, complete)))
    filled = cache.prefill(*pack(prompts))
    max_abs = 0.0
    max_fraction = 0.0
    positions = 0

    def check(actual, reference):
        nonlocal max_abs, max_fraction, positions
        atol, rtol = settings["atol"], settings["rtol"]
        torch.testing.assert_close(actual, reference, atol=atol, rtol=rtol)
        diff = (actual - reference).abs()
        max_abs = max(max_abs, diff.max().item())
        max_fraction = max(max_fraction, (diff / (atol + rtol * reference.abs())).max().item())
        positions += diff.numel() // model.config.vocab_size

    margins = []
    for index, (prompt, row) in enumerate(zip(prompts, generated, strict=True)):
        check(filled[index, :len(prompt)], expected[index][:len(prompt)])
        decisions = len(row.token_ids) + row.eos
        if decisions:
            candidates = expected[index][len(prompt) - 1:len(prompt) - 1 + decisions, EOS:]
            top_two = candidates.topk(2).values
            margins.append((top_two[:, 0] - top_two[:, 1]).min().item())
    for step in range(max(len(row.token_ids) for row in generated)):
        ids = torch.tensor(
            [row.token_ids[step] if step < len(row.token_ids) else PAD for row in generated], device="cpu",
        )
        active = ids.ne(PAD)
        decoded = cache.decode(ids, active)
        for index in active.nonzero(as_tuple=True)[0].tolist():
            check(decoded[index], expected[index][len(prompts[index]) + step])
    return {"positions": positions, "max_abs_logit_diff": max_abs, "max_tolerance_fraction": max_fraction,
            "min_reference_top2_gap": min(margins) if margins else None}


def fixed_example_checks(model, tokenizer, generation, settings, budget, output):
    prompts = encode_prompts(tokenizer, generation["prompts"])
    limit = generation["max_new_tokens"]
    reference = generate_ids(model, prompts, limit).rows
    cached = generate_ids(model, prompts, limit, use_cache=True).rows
    singleton = tuple(generate_ids(model, [row], limit, use_cache=True).rows[0] for row in prompts)
    singleton_reference = tuple(generate_ids(model, [row], limit).rows[0] for row in prompts)
    old = fixed_examples(model, tokenizer, generation, budget)
    if reference != cached or reference != singleton or reference != singleton_reference:
        raise ValueError("greedy results differ with cache or batch composition")

    summaries = []
    raw_examples = []
    for index, (row, example) in enumerate(zip(reference, old, strict=True), 1):
        raw = b"".join(tokenizer.byte_vocabulary[token - BYTE_OFFSET] for token in row.token_ids)
        decoded = raw.decode("utf-8", errors="replace")
        if (list(row.token_ids), row.stop, decoded) != (example["token_ids"], example["stop"], example["continuation"]):
            raise ValueError("L3 and L4 greedy conditions differ")
        words = re.findall(r"[A-Za-z]+", decoded.lower())
        trigrams = Counter(zip(words, words[1:], words[2:]))
        try:
            tokenizer.decode(row.token_ids)
            utf8 = True
        except UnicodeDecodeError:
            utf8 = False
        summary = {"example": index, "tokens": len(row.token_ids), "stop": row.stop, "eos": row.eos,
                   "utf8": utf8, "repeated_word_trigrams": sum(count - 1 for count in trigrams.values()),
                   "sentence_marks": sum(mark in ".!?" for mark in decoded),
                   "ends_with_sentence_mark": decoded.rstrip().endswith((".", "!", "?"))}
        summaries.append(summary)
        raw_examples.append({**summary, **example, "utf8_hex": raw.hex()})
    with output.open("xb") as stream:
        stream.write(json_line(raw_examples))
    return summaries, compare_positions(model, prompts, reference, settings)


def benchmark_prompts(case: dict, tokenizer: ByteBPE, generation: dict) -> tuple:
    """Construct fixed synthetic prefixes from the frozen prompt strings."""
    length = case["prompt_tokens"] - 1
    patterns = [tokenizer.encode(prompt + " ") for prompt in generation["prompts"]]
    rows = []
    for index in range(case["batch_size"]):
        pattern = patterns[index % len(patterns)]
        rows.append((BOS, *(pattern * ((length + len(pattern) - 1) // len(pattern)))[:length]))
    return tuple(rows)


def measure(model, tokenizer, generation, settings, case, use_cache, budget):
    prompts = benchmark_prompts(case, tokenizer, generation)
    limit = settings["generated_tokens"]
    trials = []
    initial_resources = resources()
    expected = None
    for round_number in range(settings["warmups"] + settings["trials"]):
        budget.check()
        run = generate_ids(model, prompts, limit, use_cache=use_cache)
        if expected is None:
            expected = run.rows
        elif expected != run.rows:
            raise ValueError("greedy results differ between repetitions")
        if round_number < settings["warmups"]:
            continue
        tokens = sum(len(row.token_ids) for row in run.rows)
        trials.append({"prefill_seconds": run.prefill_seconds, "ttft_seconds": run.ttft_seconds,
                       "tpot_seconds": run.tpot_seconds, "total_seconds": run.total_seconds,
                       "tokens_per_second": tokens / run.total_seconds})
    measured_resources = budget.result()
    medians = {key: statistics.median(row[key] for row in trials) if trials[0][key] is not None else None
               for key in trials[0]}
    theoretical_bytes = 2 * model.config.layers * len(prompts) * model.config.width * run.cache_capacity * 4
    if run.cache_bytes != theoretical_bytes:
        raise ValueError("KV allocation does not match the expected payload size")
    return {"cache": use_cache, "trials": trials, "medians": medians, "cache_bytes": run.cache_bytes,
            "cache_capacity": run.cache_capacity, "cache_theoretical_bytes": theoretical_bytes,
            "input_sha256": sha256(json_line(prompts)),
            "output_sha256": sha256(json_line([[row.token_ids, row.stop] for row in expected])),
            "row_tokens": [len(row.token_ids) for row in expected], "row_stops": [row.stop for row in expected],
            "peak_rss_before_generation_kib": initial_resources["peak_rss_kib"],
            **measured_resources}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True, help="existing private output directory")
    parser.add_argument("--l3-run", type=Path, required=True, help="directory with the frozen L3 condition record")
    parser.add_argument("--checkpoints", type=Path, required=True)
    parser.add_argument("--worker", nargs=2, metavar=("CASE", "MODE"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.run.is_dir() or args.run.stat().st_mode & 0o077:
        parser.error("--run must be an existing private directory")
    os.umask(0o077)
    settings = json.loads(checked_bytes(args.config, BENCH_SHA256, "benchmark policy"))
    torch.set_default_dtype(torch.float32)
    torch.set_num_threads(settings["threads"])
    torch.set_num_interop_threads(settings["interop_threads"])
    torch.use_deterministic_algorithms(True)
    torch.backends.fp32_precision = "ieee"
    budget = Budget(settings)
    model, tokenizer, generation, weights_hash, store, entry = load_inference(args)

    if args.worker:
        index, mode = args.worker
        if mode not in ("reference", "cache"):
            parser.error("invalid benchmark worker mode")
        result = measure(model, tokenizer, generation, settings, settings["cases"][int(index)],
                         mode == "cache", budget)
        check_preserved(model, weights_hash, store, entry)
        budget.check()
    else:
        fixed, fixed_diff = fixed_example_checks(
            model, tokenizer, generation, settings, budget, args.run / "fixed-examples.json",
        )
        cases = []
        command = [sys.executable, "-B", "-m", "minilm.generate", "--config", str(args.config),
                   "--run", str(args.run), "--l3-run", str(args.l3_run), "--checkpoints", str(args.checkpoints)]
        for index, case in enumerate(settings["cases"]):
            readings = []
            for mode in ("reference", "cache"):
                budget.check()
                remaining = settings["max_wall_seconds"] - (time.monotonic() - budget.start)
                proc = subprocess.run(
                    [*command, "--worker", str(index), mode], capture_output=True, check=False,
                    timeout=max(0, remaining), env={**os.environ, "CUDA_VISIBLE_DEVICES": ""},
                )
                (args.run / f"bench-{index}-{mode}.json").write_bytes(proc.stdout)
                (args.run / f"bench-{index}-{mode}.stderr").write_bytes(proc.stderr)
                proc.check_returncode()
                readings.append(json.loads(proc.stdout))
            reference, cached = readings
            for key in ("input_sha256", "output_sha256", "row_tokens", "row_stops"):
                if reference[key] != cached[key]:
                    raise ValueError(f"benchmark mismatch in {key}")
            prompts = benchmark_prompts(case, tokenizer, generation)
            replay = generate_ids(model, prompts, settings["generated_tokens"]).rows
            if sha256(json_line([[row.token_ids, row.stop] for row in replay])) != reference["output_sha256"]:
                raise ValueError("benchmark replay differs from timed generation")
            parity = compare_positions(model, prompts, replay, settings)
            cases.append({**case, "reference": reference, "cached": cached, "parity": parity,
                          "speedup": cached["medians"]["tokens_per_second"] /
                          reference["medians"]["tokens_per_second"]})
        check_preserved(model, weights_hash, store, entry)
        budget.check()
        result = {"settings": settings, "model_parameters": sum(p.numel() for p in model.parameters()),
                  "checkpoint_sha256": entry["sha256"], "model_weights_sha256": weights_hash,
                  "tokenizer_sha256": json.loads((PROJECT / "configs/l1.json").read_bytes())["tokenizer_sha256"],
                  "fixed_examples": fixed, "fixed_parity": fixed_diff, "cases": cases, **budget.result()}
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0
