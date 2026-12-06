"""Independent nested-loop reference for the frozen affine/squared-loss workload."""

from random import Random

TRAIN_X = [[1, 0], [0, 1], [1, 1], [-1, 1]]
TRAIN_Y = [2.5, -0.5, 1.5, -2.5]
TRAIN_STEPS = 60
LEARNING_RATE = 0.1


def fixture(m, n, p):
    rng = Random(206)
    return (
        [[rng.uniform(-1, 1) for _ in range(n)] for _ in range(m)],
        [[rng.uniform(-1, 1) for _ in range(p)] for _ in range(n)],
        [rng.uniform(-1, 1) for _ in range(p)],
    )


def affine(left, right, bias):
    return [[sum(value * row[j] for value, row in zip(inputs, right)) + shift
             for j, shift in enumerate(bias)] for inputs in left]


def squared_loss(values):
    return sum(value ** 2 for row in values for value in row)


def squared_gradients(left, right, values):
    slopes = [[2 * value for value in row] for row in values]
    dleft = [[sum(a * b for a, b in zip(slope, column)) for column in right]
             for slope in slopes]
    dright = [[sum(left[i][k] * slopes[i][j] for i in range(len(left)))
               for j in range(len(right[0]))] for k in range(len(right))]
    dbias = [sum(column) for column in zip(*slopes)]
    return dleft, dright, dbias


def training_reference():
    weights = [0.0, 0.0]
    bias = 0.0
    history = []
    for step in range(TRAIN_STEPS + 1):
        residuals = [sum(x * w for x, w in zip(row, weights)) + bias - y
                     for row, y in zip(TRAIN_X, TRAIN_Y)]
        loss = sum(r * r for r in residuals) / len(TRAIN_Y)
        history.append((loss, tuple(weights), bias))
        if step < TRAIN_STEPS:
            dw = [2 * sum(row[j] * r for row, r in zip(TRAIN_X, residuals)) / len(TRAIN_Y)
                  for j in range(2)]
            db = 2 * sum(residuals) / len(TRAIN_Y)
            weights = [w - LEARNING_RATE * delta for w, delta in zip(weights, dw)]
            bias -= LEARNING_RATE * db
    return history
