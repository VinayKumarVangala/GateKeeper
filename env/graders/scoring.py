"""Shared scoring for the task graders, based on what the agent's rules actually blocked."""

from typing import Any, Dict, List

MIN_SCORE = 0.01
MAX_SCORE = 0.99


def _get(item: Any, key: str) -> Any:
    return item.get(key) if isinstance(item, dict) else getattr(item, key, None)


def extract_outcomes(state_history: List[Any]) -> List[Dict[str, Any]]:
    """Accept per-step outcomes, or state snapshots that carry them in `step_history`."""
    if not state_history:
        return []
    latest = _get(state_history[-1], "step_history")
    return list(latest) if latest is not None else list(state_history)


def compute_metrics(outcomes: List[Dict[str, Any]]) -> Dict[str, float]:
    """Precision, recall, false positive rate and response speed over the given steps."""
    tp, fp, fn, tn = (sum(o[key] for o in outcomes) for key in ("tp", "fp", "fn", "tn"))
    first_block = next((i for i, o in enumerate(outcomes) if o["tp"] > 0), None)
    return {
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "false_positive_rate": fp / (fp + tn) if fp + tn else 0.0,
        "speed": 0.0 if first_block is None else 1.0 - first_block / len(outcomes),
    }


def score_task(
    state_history: List[Any], mode: str, speed_weight: float, usability_power: int = 1
) -> float:
    """
    Score the steps spent in `mode`: F1 x (1 - false positive rate) x response speed.

    The factors multiply, so doing nothing (no recall) and blocking everyone
    (false positive rate of 1) both end at the minimum score.
    """
    outcomes = [o for o in extract_outcomes(state_history) if o["mode"] == mode]
    metrics = compute_metrics(outcomes)

    precision, recall = metrics["precision"], metrics["recall"]
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    usability = (1.0 - metrics["false_positive_rate"]) ** usability_power
    speed = 1.0 - speed_weight * (1.0 - metrics["speed"])

    return max(MIN_SCORE, min(f1 * usability * speed, MAX_SCORE))
