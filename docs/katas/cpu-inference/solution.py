"""Solutions for inference activation lifetimes and one weight channel."""

from struct import pack, unpack


def release_schedule(steps, outputs):
    last_use = {}
    for index, (_, source) in enumerate(steps):
        last_use[source] = index
    for name in outputs:
        last_use[name] = len(steps)
    return tuple(source if last_use[source] == index else None
                 for index, (_, source) in enumerate(steps))


def encode_channel(weights):
    peak = max(map(abs, weights))
    scale = unpack("<f", pack("<f", max(peak / 127, 2**-149)))[0] if peak else 1.
    codes = tuple(max(-127, min(127, round(weight / scale))) for weight in weights)
    return codes, scale
