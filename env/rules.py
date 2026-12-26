"""Mitigation rules: turning an agent's action into a rule, and filtering traffic with it."""

import random
from typing import Any, Dict, List

DEFAULT_DURATION = 60
DEFAULT_LIMIT = 10

# The request field each action's target refers to. WAF rules name their own field.
TARGET_FIELDS = {
    "block_ip": "ip",
    "rate_limit_ip": "ip",
    "enable_challenge": "ip",
    "whitelist_ip": "ip",
    "rate_limit_path": "path",
}
WAF_FIELDS = ("ip", "path")


def _whole_number(params: Dict[str, Any], key: str, default: int) -> int:
    try:
        value = int(params.get(key, default))
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a whole number")
    if value < 0:
        raise ValueError(f"{key} cannot be negative")
    return value


def build_rule(action_type: str, params: Dict[str, Any], current_step: int) -> Dict[str, Any]:
    """Return the rule for an action. Raises ValueError if the action cannot take effect."""
    if action_type == "add_waf_rule":
        field, target = params.get("field", "path"), params.get("pattern")
        if field not in WAF_FIELDS:
            raise ValueError(f"field must be one of: {', '.join(WAF_FIELDS)}")
    elif action_type in TARGET_FIELDS:
        field = TARGET_FIELDS[action_type]
        target = params.get(field) or params.get("target")
    else:
        raise ValueError(f"unknown action: {action_type}")

    if not target:
        raise ValueError(f"{action_type} needs a target {field}")

    duration = _whole_number(params, "duration", DEFAULT_DURATION)
    return {
        "type": action_type,
        "field": field,
        "target": target,
        "limit": _whole_number(params, "limit", DEFAULT_LIMIT),
        "expires_at": current_step + duration,
    }


def add_rule(rules: List[Dict[str, Any]], rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Add a rule, replacing an earlier one of the same type for the same target."""
    key = (rule["type"], rule["field"], rule["target"])
    return [r for r in rules if (r["type"], r["field"], r["target"]) != key] + [rule]


def _limit_requests(
    logs: List[Dict[str, Any]], field: str, target: str, limit: int, rng: random.Random
) -> List[Dict[str, Any]]:
    """
    Keep at most `limit` requests for the target.

    The survivors are drawn at random, because a limiter cannot tell which
    requests are legitimate and the simulator lists legitimate ones first.
    """
    matching = [i for i, log in enumerate(logs) if log[field] == target]
    if len(matching) <= limit:
        return logs
    dropped = set(rng.sample(matching, len(matching) - limit))
    return [log for i, log in enumerate(logs) if i not in dropped]


def apply_rules(
    rules: List[Dict[str, Any]], logs: List[Dict[str, Any]], rng: random.Random
) -> List[Dict[str, Any]]:
    """Filter one step of traffic. Whitelisted IPs skip every other rule."""
    trusted_ips = {r["target"] for r in rules if r["type"] == "whitelist_ip"}
    trusted = [log for log in logs if log["ip"] in trusted_ips]
    remaining = [log for log in logs if log["ip"] not in trusted_ips]

    # Blocks run first, so blocked traffic does not use up a rate limit.
    blocked = {(r["field"], r["target"]) for r in rules if r["type"] in ("block_ip", "add_waf_rule")}
    remaining = [
        log for log in remaining if not any((field, log[field]) in blocked for field in WAF_FIELDS)
    ]

    for rule in rules:
        field, target = rule["field"], rule["target"]
        if rule["type"] == "enable_challenge":
            remaining = [
                log for log in remaining if log[field] != target or rng.random() >= 0.5
            ]
        elif rule["type"] in ("rate_limit_ip", "rate_limit_path"):
            remaining = _limit_requests(remaining, field, target, rule["limit"], rng)

    return trusted + remaining
