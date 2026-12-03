"""Decoder-only Transformer and masked next-token loss."""

from dataclasses import dataclass

import torch
from torch import Tensor, nn
from torch.nn import functional as F


@dataclass(frozen=True, slots=True)
class ModelConfig:
    vocab_size: int
    context_length: int
    width: int
    heads: int
    layers: int
    ffn_width: int

    def __post_init__(self) -> None:
        dimensions = (self.vocab_size, self.context_length, self.width, self.heads, self.layers, self.ffn_width)
        if any(type(value) is not int or value < 1 for value in dimensions):
            raise ValueError("model dimensions must be positive integers")
        if self.width % self.heads:
            raise ValueError("width must be divisible by heads")


def _valid_mask(token_ids: Tensor, valid: Tensor | None) -> Tensor:
    if token_ids.ndim != 2 or token_ids.numel() == 0 or token_ids.dtype != torch.long:
        raise ValueError("token_ids must be a nonempty [batch, time] torch.long tensor")
    if valid is None:
        return torch.ones_like(token_ids, dtype=torch.bool)
    if valid.shape != token_ids.shape or valid.dtype != torch.bool or valid.device != token_ids.device:
        raise ValueError("valid must be a boolean mask matching token_ids in shape and device")
    return valid


class CausalSelfAttention(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.heads = config.heads
        self.head_width = config.width // config.heads
        self.scale = self.head_width ** -0.5
        self.qkv = nn.Linear(config.width, 3 * config.width)
        self.out = nn.Linear(config.width, config.width)

    def forward(self, x: Tensor, allowed: Tensor) -> Tensor:
        batch, length, width = x.shape
        qkv = self.qkv(x).view(batch, length, 3, self.heads, self.head_width)
        query, key, value = qkv.permute(2, 0, 3, 1, 4).unbind(0)
        scores = (query @ key.transpose(-2, -1)) * self.scale
        weights = scores.masked_fill(~allowed, float("-inf")).softmax(dim=-1)
        attended = (weights @ value).transpose(1, 2).reshape(batch, length, width)
        return self.out(attended)


class DecoderBlock(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.attention_norm = nn.LayerNorm(config.width)
        self.attention = CausalSelfAttention(config)
        self.mlp_norm = nn.LayerNorm(config.width)
        self.mlp = nn.Sequential(
            nn.Linear(config.width, config.ffn_width),
            nn.GELU(),
            nn.Linear(config.ffn_width, config.width),
        )

    def forward(self, x: Tensor, allowed: Tensor) -> Tensor:
        x = x + self.attention(self.attention_norm(x), allowed)
        return x + self.mlp(self.mlp_norm(x))


class DecoderLM(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.config = config
        self.token_embedding = nn.Embedding(config.vocab_size, config.width)
        self.position_embedding = nn.Embedding(config.context_length, config.width)
        self.blocks = nn.ModuleList(DecoderBlock(config) for _ in range(config.layers))
        self.final_norm = nn.LayerNorm(config.width)
        self.register_buffer("_causal", torch.ones(
            config.context_length, config.context_length, dtype=torch.bool,
        ).tril(), persistent=False)
        self.register_buffer("_diagonal", torch.eye(config.context_length, dtype=torch.bool), persistent=False)
        self.apply(self._init_weights)

    @staticmethod
    def _init_weights(module: nn.Module) -> None:
        if isinstance(module, (nn.Linear, nn.Embedding)):
            nn.init.normal_(module.weight, mean=0.0, std=0.02)
        if isinstance(module, nn.Linear) and module.bias is not None:
            nn.init.zeros_(module.bias)

    def forward(self, token_ids: Tensor, valid: Tensor | None = None) -> Tensor:
        valid = _valid_mask(token_ids, valid)
        length = token_ids.shape[1]
        if length > self.config.context_length:
            raise ValueError("sequence exceeds context length")

        positions = (valid.long().cumsum(dim=1) - 1).clamp_min(0)
        allowed = self._causal[:length, :length] & valid[:, None, :]
        # A padded query gets a finite softmax even if every real key is masked.
        allowed = allowed | (~valid[:, :, None] & self._diagonal[:length, :length])
        allowed = allowed[:, None, :, :]
        x = self.token_embedding(token_ids) + self.position_embedding(positions)
        for block in self.blocks:
            x = block(x, allowed)
        logits = F.linear(self.final_norm(x), self.token_embedding.weight)
        return logits.masked_fill(~valid[:, :, None], 0.0)


@dataclass(frozen=True, slots=True)
class NextTokenLoss:
    total: Tensor
    tokens: int

    @property
    def mean(self) -> Tensor:
        return self.total / self.tokens


def next_token_loss(logits: Tensor, token_ids: Tensor, valid: Tensor | None = None) -> NextTokenLoss:
    """Sum NLL over adjacent pairs whose input and target are both valid."""
    valid = _valid_mask(token_ids, valid)
    if logits.ndim != 3 or logits.shape[:2] != token_ids.shape or logits.device != token_ids.device:
        raise ValueError("logits must match token_ids in batch, time and device")
    pairs = valid[:, :-1] & valid[:, 1:]
    tokens = int(pairs.sum().item())
    if tokens == 0:
        raise ValueError("no valid next-token targets")
    targets = token_ids[:, 1:].masked_fill(~pairs, 0).unsqueeze(-1)
    scores = logits[:, :-1, :]
    if scores.dtype in (torch.float16, torch.bfloat16):
        scores = scores.float()
    # Mask scores before log_softmax so excluded non-finite logits cannot affect gradients.
    scores = scores.masked_fill(~pairs.unsqueeze(-1), 0.0)
    # Use the deterministic CUDA path for gather instead of the spatial NLL kernel.
    log_probs = F.log_softmax(scores, dim=-1)
    nll = -log_probs.gather(dim=-1, index=targets).squeeze(-1)
    total = nll.masked_fill(~pairs, 0.0).sum()
    return NextTokenLoss(total, tokens)
