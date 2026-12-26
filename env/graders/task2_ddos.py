from typing import Any, List

from .scoring import score_task


def evaluate(state_history: List[Any]) -> float:
    """Score DDoS mitigation, where a slow response costs more."""
    return score_task(state_history, mode="ddos", speed_weight=0.3)
