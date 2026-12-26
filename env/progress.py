"""Plain-text progress and live scores for the demo page."""

from .gatekeeper_env import GatekeeperEnv
from .graders import task1_bruteforce, task2_ddos, task3_multivector

FULL_RUN = "All phases (300 steps)"

# Demo page label -> task id for GatekeeperEnv.reset
ATTACKS = {
    "Brute force": "task1_bruteforce",
    "DDoS": "task2_ddos",
    "Combined attack": "task3_multivector",
    FULL_RUN: None,
}

GRADERS = {
    "task1_bruteforce": task1_bruteforce.evaluate,
    "task2_ddos": task2_ddos.evaluate,
    "task3_multivector": task3_multivector.evaluate,
}


def describe_progress(env: GatekeeperEnv) -> str:
    """Markdown with the score so far for each attack seen, and the requests blocked."""
    outcomes = env.state().step_history
    total_steps = env.TASK_STEPS if env.task else env.MAX_STEPS
    seen_modes = {o["mode"] for o in outcomes}

    scores = [
        f"{label}: **{GRADERS[task](outcomes):.2f}**"
        for label, task in ATTACKS.items()
        if task and env.TASK_MODES[task] in seen_modes
    ]
    tp, fp, fn, tn = (sum(o[key] for o in outcomes) for key in ("tp", "fp", "fn", "tn"))

    heading = f"### Score so far (0.01 to 0.99)\n\n{' | '.join(scores) or 'No attack yet'}"
    if env.is_done:
        heading = heading.replace("Score so far", "Final score")
    status = f"Step {len(outcomes)} of {total_steps}"
    if env.is_done:
        status += ". Episode finished: reset to play again."
    return (
        f"{heading}\n\n{status}\n\n"
        f"- Attack requests blocked: {tp} of {tp + fn}\n"
        f"- Legitimate requests blocked by mistake: {fp} of {fp + tn}"
    )
