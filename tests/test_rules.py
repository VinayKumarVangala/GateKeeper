import asyncio
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from env.gatekeeper_env import GatekeeperEnv
from env.models import ActionModel
from env.rules import add_rule, apply_rules, build_rule


def requests(*pairs):
    return [{"ip": ip, "path": path} for ip, path in pairs]


def apply(logs, *actions):
    rules = []
    for action_type, params in actions:
        rules = add_rule(rules, build_rule(action_type, params, current_step=0))
    return apply_rules(rules, logs, random.Random(1))


def test_rate_limit_path_limits_only_that_path():
    logs = requests(*[(f"1.1.1.{i}", "/login") for i in range(20)], *[("2.2.2.2", "/home")] * 5)
    left = apply(logs, ("rate_limit_path", {"path": "/login", "limit": 3}))
    assert sum(log["path"] == "/login" for log in left) == 3
    assert sum(log["path"] == "/home" for log in left) == 5


def test_rate_limit_does_not_favour_the_first_requests():
    logs = requests(*[(f"1.1.1.{i}", "/login") for i in range(20)])
    left = apply(logs, ("rate_limit_path", {"path": "/login", "limit": 5}))
    assert left != logs[:5]


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"pattern": "/login"}, [("1.1.1.1", "/home"), ("2.2.2.2", "/home")]),
        ({"field": "ip", "pattern": "1.1.1.1"}, [("2.2.2.2", "/login"), ("2.2.2.2", "/home")]),
    ],
)
def test_waf_rule_blocks_matching_requests(params, expected):
    logs = requests(
        ("1.1.1.1", "/login"), ("1.1.1.1", "/home"), ("2.2.2.2", "/login"), ("2.2.2.2", "/home")
    )
    assert apply(logs, ("add_waf_rule", params)) == requests(*expected)


@pytest.mark.parametrize(
    "rule",
    [
        ("block_ip", {"ip": "1.1.1.1"}),
        ("rate_limit_ip", {"ip": "1.1.1.1", "limit": 0}),
        ("rate_limit_path", {"path": "/login", "limit": 0}),
        ("add_waf_rule", {"pattern": "/login"}),
        ("enable_challenge", {"ip": "1.1.1.1"}),
    ],
)
def test_whitelisted_ip_skips_every_other_rule(rule):
    logs = requests(*[("1.1.1.1", "/login")] * 20)
    assert len(apply(logs, rule)) < 20
    assert len(apply(logs, rule, ("whitelist_ip", {"ip": "1.1.1.1"}))) == 20


def test_repeating_an_action_replaces_the_rule():
    logs = requests(*[("1.1.1.1", "/login")] * 20)
    left = apply(
        logs,
        ("rate_limit_path", {"path": "/login", "limit": 2}),
        ("rate_limit_path", {"path": "/login", "limit": 8}),
    )
    assert len(left) == 8


@pytest.mark.parametrize(
    "action_type, params",
    [
        ("blok_ip", {"ip": "1.1.1.1"}),
        ("rate_limit_path", {}),
        ("add_waf_rule", {"field": "is_attack", "pattern": True}),
        ("block_ip", {"ip": "1.1.1.1", "duration": "soon"}),
        ("rate_limit_ip", {"ip": "1.1.1.1", "limit": -1}),
    ],
)
def test_invalid_actions_are_reported_and_change_nothing(action_type, params):
    async def one_step():
        env = GatekeeperEnv()
        await env.reset("task1_bruteforce")
        result = await env.step(ActionModel(action_type=action_type, parameters=params))
        return result["info"]["action_error"], env.state().active_mitigations

    error, rules = asyncio.run(one_step())
    assert error
    assert rules == []


def test_rules_expire():
    async def episode():
        env = GatekeeperEnv()
        await env.reset("task1_bruteforce")
        rule = ActionModel(action_type="add_waf_rule", parameters={"pattern": "/login", "duration": 2})
        await env.step(rule)
        counts = [len(env.state().active_mitigations)]
        for _ in range(2):
            await env.step(ActionModel(action_type="noop"))
            counts.append(len(env.state().active_mitigations))
        return counts

    assert asyncio.run(episode()) == [1, 1, 0]
