"""Small, read-only SQL executor over in-memory tables."""

from .engine import Database, Plan
from .syntax import SQLError, parse

__all__ = ["Database", "Plan", "SQLError", "parse"]
