"""Optional independent float64 check in an already available CPU PyTorch environment."""

from autodiff_lab.tensor import Tensor
from tensor_tests.reference import fixture


def main():
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    options = {"device": "cpu", "dtype": torch.float64, "requires_grad": True}
    checked = 0
    for m, n, p in [(1, 1, 1), (2, 3, 2), (3, 2, 4)]:
        left, right, bias = fixture(m, n, p)
        for bias_shape in [(), (p,), (1, p), (m, 1)]:
            source = tuple(i / 3 - 0.2 for i in range(max(m, p)))
            shift_values = source[:m] if bias_shape == (m, 1) else source[:p] if bias_shape else source[:1]
            tensors = (Tensor([v for row in left for v in row], (m, n)),
                       Tensor([v for row in right for v in row], (n, p)),
                       Tensor(shift_values, bias_shape))
            refs = (torch.tensor(left, **options), torch.tensor(right, **options),
                    torch.tensor(shift_values, device="cpu", dtype=torch.float64)
                    .reshape(bias_shape).requires_grad_())

            a, b, bias_tensor = tensors
            result = a @ b + bias_tensor
            loss = (result * result).sum()
            loss.backward()
            x, y, z = refs
            expected = x @ y + z
            target = (expected * expected).sum()
            target.backward()
            for actual, reference in [(result, expected), (loss, target)]:
                observed = torch.tensor(actual.data, device="cpu", dtype=torch.float64)
                torch.testing.assert_close(observed, reference.detach().flatten(), atol=1e-6, rtol=1e-5)
            for actual, reference in zip(tensors, refs):
                gradient = torch.tensor(actual.grad, device="cpu", dtype=torch.float64)
                torch.testing.assert_close(gradient, reference.grad.flatten(), atol=1e-6, rtol=1e-5)
            checked += 1
    print(f"PyTorch {torch.__version__}: {checked} CPU float64 configurations match")


if __name__ == "__main__":
    main()
