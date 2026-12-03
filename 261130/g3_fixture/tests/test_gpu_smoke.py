"""Small numeric fixture, with the CPU negative test also available without CUDA."""
import os

import pytest
import torch

from gpu_smoke import BF16, FP32, accepted, compare, configure, numeric_pass


def test_numeric_checker_detects_wrong_loss():
    configure()
    ref = numeric_pass("cpu", "fp32")
    mutated = {**ref, "loss": ref["loss"] + 0.01}
    for tolerance in (FP32, BF16):
        assert accepted(compare(ref, ref, tolerance))
        assert not accepted(compare(mutated, ref, tolerance))


@pytest.mark.skipif(os.environ.get("G3_RUN_CUDA") != "1", reason="explicit GPU allocation required")
def test_cuda_fp32_matches_cpu():
    configure()
    assert torch.cuda.is_available()
    assert accepted(compare(numeric_pass("cuda", "fp32"), numeric_pass("cpu", "fp32"), FP32))
