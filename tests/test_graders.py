import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from env.gatekeeper_env import GatekeeperEnv
from env.graders import task1_bruteforce, task2_ddos, task3_multivector
from env.graders.scoring import MAX_SCORE, MIN_SCORE, compute_metrics
from env.models import ActionModel

GRADERS = {
    "task1_bruteforce": task1_bruteforce.evaluate,
    "task2_ddos": task2_ddos.evaluate,
    "task3_multivector": task3_multivector.evaluate,
}


def block(ip):
    return ActionModel(action_type="block_ip", parameters={"ip": ip, "duration": 60})


def idle(env, observation):
    return ActionModel(action_type="noop")


def block_most_suspicious(env, observation):
    scores = observation.anomaly_scores
    return block(max(scores, key=scores.get)) if scores else idle(env, observation)


def block_legitimate_users(env, observation):
    return block(env.traffic_gen.legit_ips[observation.timestamp % 50])


def play(task, policy, delay=0):
    async def episode():
        env = GatekeeperEnv()
        result = await env.reset(task)
        while not result["done"]:
            observation = result["observation"]
            acting = policy if observation.timestamp >= delay else idle
            result = await env.step(acting(env, observation))
        return env.state()

    return asyncio.run(episode())


def outcome(tp=0, fp=0, fn=0, tn=0, mode="bruteforce"):
    return {"mode": mode, "tp": tp, "fp": fp, "fn": fn, "tn": tn}


@pytest.mark.parametrize("task", GRADERS)
def test_only_useful_agents_score_above_the_minimum(task):
    grade = GRADERS[task]
    assert grade([play(task, idle)]) == MIN_SCORE
    assert grade([play(task, block_legitimate_users)]) == MIN_SCORE
    assert grade([play(task, block_most_suspicious)]) > MIN_SCORE


@pytest.mark.parametrize("task", GRADERS)
def test_slower_response_scores_lower(task):
    grade = GRADERS[task]
    prompt = grade([play(task, block_most_suspicious)])
    late = grade([play(task, block_most_suspicious, delay=25)])
    assert prompt > late


def test_blocking_the_three_attackers_solves_bruteforce():
    def block_attackers(env, observation):
        return block(env.traffic_gen.attacker_ips[observation.timestamp % 3])

    assert GRADERS["task1_bruteforce"]([play("task1_bruteforce", block_attackers)]) > 0.9


def test_blocking_ddos_sources_is_rewarded():
    env = GatekeeperEnv()

    async def episode():
        await env.reset("task2_ddos")
        for ip in env.traffic_gen.attacker_ips:
            env.state().active_mitigations.append(
                {"type": "block_ip", "field": "ip", "target": ip, "limit": 10, "expires_at": 999}
            )
        return await env.step(ActionModel(action_type="noop"))

    assert asyncio.run(episode())["reward"] > 0
    assert env.state().step_history[0]["fn"] == 0
    assert env.state().step_history[0]["fp"] == 0


def test_metrics_match_a_hand_worked_example():
    metrics = compute_metrics([outcome(fn=10, tn=5), outcome(tp=6, fp=2, fn=4, tn=3)])
    assert metrics == pytest.approx(
        {"precision": 0.75, "recall": 0.3, "false_positive_rate": 0.2, "speed": 0.5}
    )


def test_score_limits():
    evaluate = GRADERS["task1_bruteforce"]
    assert evaluate([]) == MIN_SCORE
    assert evaluate([outcome(tp=10, fp=5)]) == MIN_SCORE  # blocks everyone
    assert evaluate([outcome(tp=10, tn=5)]) == MAX_SCORE
    assert evaluate([outcome(tp=10, tn=5, mode="ddos")]) == MIN_SCORE


def test_false_positives_cost_more_in_the_multivector_task():
    counts = {"tp": 10, "fp": 2, "tn": 8}
    single = GRADERS["task1_bruteforce"]([outcome(**counts)])
    combined = GRADERS["task3_multivector"]([outcome(**counts, mode="multivector")])
    assert combined < single


def test_agent_observation_does_not_reveal_attack_labels():
    async def first_observation():
        return (await GatekeeperEnv().reset("task1_bruteforce"))["observation"]

    assert "is_attack" not in asyncio.run(first_observation()).model_dump_json()


def test_full_episode_still_covers_every_phase():
    state = play(None, idle)
    assert len(state.step_history) == 300
    assert {o["mode"] for o in state.step_history} == {"normal", "bruteforce", "ddos", "multivector"}


def test_unknown_task_is_rejected():
    with pytest.raises(ValueError):
        asyncio.run(GatekeeperEnv().reset("task9"))


def test_scores_repeat_across_processes():
    code = (
        "import logging; from tests.test_graders import *; logging.disable();"
        "print([g([play(t, block_most_suspicious)]) for t, g in GRADERS.items()])"
    )
    runs = {
        subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, check=True, capture_output=True, text=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        ).stdout
        for seed in ("1", "2")
    }
    assert len(runs) == 1
