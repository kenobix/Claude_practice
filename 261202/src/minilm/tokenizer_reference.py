"""Compare the local tokenizer to the pinned Hugging Face implementation."""

from collections.abc import Sequence
from time import perf_counter

from tokenizers import Regex, Tokenizer, decoders
from tokenizers.models import BPE
from tokenizers.pre_tokenizers import ByteLevel, Sequence as PreTokenizerSequence, Split
from tokenizers.trainers import BpeTrainer

from minilm.tokenizer import BYTE_OFFSET, PIECE_PATTERN, SPECIAL_IDS, ByteBPE


# ByteLevel uses these characters for directly printable bytes, and consecutive
# code points starting at U+0100 for the remaining bytes.
_PRINTABLE = set(range(33, 127)) | set(range(161, 173)) | set(range(174, 256))
_REPLACEMENTS = {value: chr(256 + index) for index, value in enumerate(sorted(set(range(256)) - _PRINTABLE))}
_BYTE_SYMBOLS = tuple(chr(value) if value in _PRINTABLE else _REPLACEMENTS[value] for value in range(256))
# Private-use symbols cannot occur in ByteLevel output, even for literal special markers.
_SPECIAL_SYMBOLS = {chr(0xE000 + token_id): token_id for token_id in SPECIAL_IDS.values()}


def byte_level_tokenizer(model: BPE) -> Tokenizer:
    tokenizer = Tokenizer(model)
    tokenizer.pre_tokenizer = PreTokenizerSequence([
        Split(Regex(PIECE_PATTERN), behavior="isolated"),
        ByteLevel(add_prefix_space=False, use_regex=False),
    ])
    tokenizer.decoder = decoders.ByteLevel()
    return tokenizer


def from_merge_table(local: ByteBPE) -> Tokenizer:
    symbols = ["".join(_BYTE_SYMBOLS[value] for value in token) for token in local.byte_vocabulary]
    vocabulary = {**_SPECIAL_SYMBOLS, **{symbol: i for i, symbol in enumerate(symbols, BYTE_OFFSET)}}
    merges = [(symbols[left - BYTE_OFFSET], symbols[right - BYTE_OFFSET]) for left, right in local.merges]
    return byte_level_tokenizer(BPE(vocab=vocabulary, merges=merges))


def compare(
    local: ByteBPE, reloaded: ByteBPE, texts: Sequence[str], vocab_size: int, min_pair_frequency: int,
) -> dict:
    reference = from_merge_table(local)
    local_count = byte_count = 0
    for index, text in enumerate(texts):
        ids = local.encode(text)
        if ids != reloaded.encode(text):
            raise ValueError(f"saved tokenizer changed the IDs at train document {index + 1}")
        if ids != reference.encode(text, add_special_tokens=False).ids:
            raise ValueError(f"Hugging Face IDs differ at train document {index + 1}")
        if local.decode(ids) != text:
            raise ValueError(f"round trip differs at train document {index + 1}")
        local_count += len(ids)
        byte_count += len(text.encode("utf-8"))

    other = byte_level_tokenizer(BPE())
    trainer = BpeTrainer(
        vocab_size=vocab_size, min_frequency=min_pair_frequency, show_progress=False,
        initial_alphabet=list(_BYTE_SYMBOLS), special_tokens=list(_SPECIAL_SYMBOLS),
    )
    started = perf_counter()
    other.train_from_iterator(texts, trainer=trainer, length=len(texts))
    other_seconds = perf_counter() - started
    other_count = sum(len(other.encode(text, add_special_tokens=False).ids) for text in texts)
    return {
        "compared_documents": len(texts),
        "train_utf8_bytes": byte_count,
        "local_tokens": local_count,
        "local_bytes_per_token": byte_count / local_count,
        "reference_independent_vocab_size": other.get_vocab_size(),
        "reference_independent_tokens": other_count,
        "reference_independent_bytes_per_token": byte_count / other_count,
        "reference_independent_train_seconds": other_seconds,
    }
