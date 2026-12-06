"""Exercises for inference activation lifetimes and one weight channel."""


def release_schedule(steps, outputs):
    """Return one name or None per step, to release after the read finishes."""
    raise NotImplementedError("TODO: find the final use of each source")


def encode_channel(weights):
    """Return (tuple of signed codes, float32 scale) for a nonempty channel."""
    raise NotImplementedError("TODO: scale each weight and round to even")
