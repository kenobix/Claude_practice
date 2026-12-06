"""One head of causal attention over precomputed queries, keys and values."""
def attention(query, keys, values):
    """Return the weighted average over eligible key/value pairs."""
    raise NotImplementedError("TODO: scaled dot product and stable softmax")


def forward(queries, keys, values):
    """Evaluate each position using its key/value prefix."""
    raise NotImplementedError("TODO: causal attention for each position")


class Cache:
    def __init__(self):
        self.keys = []
        self.values = []

    def step(self, query, key, value):
        """Append one key/value pair and return the output at this position."""
        raise NotImplementedError("TODO: use the accumulated keys and values")
