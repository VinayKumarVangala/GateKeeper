from typing import Any, List

from .scoring import score_task


def evaluate(state_history: List[Any]) -> float:
    """Score the combined attack, where blocking legitimate users costs more."""
    return score_task(state_history, mode="multivector", speed_weight=0.2, usability_power=2)
