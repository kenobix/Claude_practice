"""Fit a two-feature linear model with tensor operations on synthetic CPU data."""

import json

from .tensor import Tensor


def train() -> list[tuple[float, tuple[float, ...], float]]:
    inputs = Tensor([1, 0, 0, 1, 1, 1, -1, 1], (4, 2))
    negative_targets = Tensor([-2.5, 0.5, -1.5, 2.5], (4, 1))
    weights = Tensor([0, 0], (2, 1))
    bias = Tensor(0)
    history = []
    for step in range(61):
        residuals = inputs @ weights + bias + negative_targets
        loss = (residuals * residuals).sum() * 0.25
        history.append((loss.data[0], weights.data, bias.data[0]))
        if step < 60:
            loss.backward()
            weights = Tensor((w - 0.1 * g for w, g in zip(weights.data, weights.grad)), (2, 1))
            bias = Tensor(bias.data[0] - 0.1 * bias.grad[0])
    return history


if __name__ == "__main__":
    states = train()
    print(json.dumps({"updates": len(states) - 1, "initial_loss": states[0][0],
                      "final_loss": states[-1][0], "weights": states[-1][1],
                      "bias": states[-1][2]}, indent=2))
