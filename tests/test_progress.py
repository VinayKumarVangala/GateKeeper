import asyncio
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from env.gatekeeper_env import GatekeeperEnv
from env.models import ActionModel
from env.progress import ATTACKS, FULL_RUN, GRADERS, describe_progress

BLOCK_LOGIN = ActionModel(action_type="add_waf_rule", parameters={"pattern": "/login"})


def play(env, task, action, steps):
    async def episode():
        await env.reset(task)
        for _ in range(steps):
            await env.step(action)

    asyncio.run(episode())
    return env


@pytest.mark.parametrize("label", [label for label, task in ATTACKS.items() if task])
def test_shown_score_is_the_grader_score(label):
    task = ATTACKS[label]
    env = play(GatekeeperEnv(), task, BLOCK_LOGIN, steps=5)
    text = describe_progress(env)
    assert f"{label}: **{GRADERS[task]([env.state()]):.2f}**" in text
    assert "Step 5 of 50" in text
    assert "finished" not in text


def test_before_the_first_step():
    text = describe_progress(play(GatekeeperEnv(), "task2_ddos", BLOCK_LOGIN, steps=0))
    assert "No attack yet" in text
    assert "Step 0 of 50" in text


def test_finished_episode_shows_the_final_score():
    text = describe_progress(play(GatekeeperEnv(), "task2_ddos", BLOCK_LOGIN, steps=50))
    assert "Final score" in text
    assert "Episode finished" in text


def test_full_run_scores_each_attack():
    text = describe_progress(play(GatekeeperEnv(), ATTACKS[FULL_RUN], BLOCK_LOGIN, steps=300))
    assert all(f"{label}: **" in text for label, task in ATTACKS.items() if task)


def test_copied_environments_do_not_affect_each_other():
    original = GatekeeperEnv()
    first, second = copy.deepcopy(original), copy.deepcopy(original)
    play(first, "task1_bruteforce", BLOCK_LOGIN, steps=3)
    play(second, "task2_ddos", BLOCK_LOGIN, steps=1)
    assert len(first.state().step_history) == 3
    assert original.state() is None
