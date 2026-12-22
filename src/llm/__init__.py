"""Optional connection layer. No network traffic on import."""

from .factory import create_client
from .schemas import LLMResult, ScoreOnly, ScoreWithReason

__all__ = ["create_client", "LLMResult", "ScoreOnly", "ScoreWithReason"]
