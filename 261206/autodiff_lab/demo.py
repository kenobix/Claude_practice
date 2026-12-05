"""Train a small tanh network on the four XOR cases using only scalar Value nodes."""

from random import Random

from .value import Value

XOR = (((0, 0), -1), ((0, 1), 1), ((1, 0), 1), ((1, 1), -1))
HIDDEN_UNITS = 4
PARAMETER_COUNT = 3 * HIDDEN_UNITS + HIDDEN_UNITS + 1
SEED = 7
STEPS = 700
LEARNING_RATE = 0.1


def initial_parameters() -> tuple[Value, ...]:
    rng = Random(SEED)
    return tuple(Value(rng.uniform(-1, 1)) for _ in range(PARAMETER_COUNT))


def _neuron(inputs, parameters: tuple[Value, ...]) -> Value:
    *weights, bias = parameters
    z = sum((w * x for w, x in zip(weights, inputs, strict=True)), start=bias)
    return z.tanh()


def predict(parameters: tuple[Value, ...], inputs: tuple[int, int]) -> Value:
    hidden_end = 3 * HIDDEN_UNITS
    hidden = tuple(
        _neuron(inputs, parameters[start : start + 3])
        for start in range(0, hidden_end, 3)
    )
    return _neuron(hidden, parameters[hidden_end:])


def loss(parameters: tuple[Value, ...]) -> Value:
    errors = (predict(parameters, inputs) - target for inputs, target in XOR)
    return sum(error * error for error in errors) / len(XOR)


def train() -> tuple[float, tuple[Value, ...]]:
    parameters = initial_parameters()
    objective = loss(parameters)
    initial_loss = objective.data
    for _ in range(STEPS):
        objective.backward()
        parameters = tuple(Value(p.data - LEARNING_RATE * p.grad) for p in parameters)
        objective = loss(parameters)
    return initial_loss, parameters


def main() -> None:
    initial_loss, parameters = train()
    print(f"Full-batch XOR | seed={SEED} | steps={STEPS} | lr={LEARNING_RATE}")
    print(f"MSE: {initial_loss:.6f} -> {loss(parameters).data:.6f}")
    correct = 0
    for inputs, target in XOR:
        score = predict(parameters, inputs).data
        label = 1 if score >= 0 else -1
        correct += label == target
        print(f"{inputs}: score={score:+.6f}, predicted={label:+d}, target={target:+d}")
    print(f"Correct: {correct}/{len(XOR)}")


if __name__ == "__main__":
    main()
