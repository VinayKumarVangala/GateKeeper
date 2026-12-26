from typing import Any, List

from .scoring import score_task


def evaluate(state_history: List[Any]) -> float:
    """Score how well the agent stopped the login brute force attack."""
    return score_task(state_history, mode="bruteforce", speed_weight=0.2)
