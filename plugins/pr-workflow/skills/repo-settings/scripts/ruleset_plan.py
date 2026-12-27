"""Builds the ruleset a repository should have from its existing one and the standard, and lists how the two differ.

Updating a ruleset replaces its whole rule list, so everything the standard doesn't name is carried over unchanged.
"""

import json

from ci_jobs import ACTIONS_APP_ID, CiChecks
from plan import Difference

_STATUS_CHECKS = "required_status_checks"
_ABSENT = "none"


def desired_ruleset(existing: dict | None, standard: dict, ci_checks: CiChecks) -> dict:
    base = existing or {"name": standard["name"], "target": "branch", "conditions": standard["conditions"], "rules": []}
    rules = _desired_rules(base["rules"], standard["rules"], ci_checks)
    return {"name": base["name"], "target": "branch", "enforcement": standard["enforcement"],
            "conditions": base["conditions"], "bypass_actors": standard["bypass_actors"], "rules": rules}


def _desired_rules(existing_rules: list[dict], standard_rules: dict, ci_checks: CiChecks) -> list[dict]:
    parameters_by_type = {rule["type"]: rule.get("parameters") or {} for rule in existing_rules}
    for rule_type, parameters in standard_rules.items():
        parameters_by_type[rule_type] = {**parameters_by_type.get(rule_type, {}), **parameters}
    _apply_ci_checks(parameters_by_type, ci_checks)
    return [{"type": rule_type, **({"parameters": parameters} if parameters else {})}
            for rule_type, parameters in parameters_by_type.items()]


def _apply_ci_checks(parameters_by_type: dict, ci_checks: CiChecks) -> None:
    if ci_checks.is_unknown():
        return
    existing = parameters_by_type.get(_STATUS_CHECKS, {})
    kept = {check["context"]: check for check in existing.get(_STATUS_CHECKS, []) if _is_actions_check(check)}
    required = [kept.get(check.name) or {"context": check.name, "integration_id": check.integration_id}
                for check in ci_checks.checks]
    required += _foreign_checks(existing)
    if not required:
        parameters_by_type.pop(_STATUS_CHECKS, None)
        return
    parameters_by_type[_STATUS_CHECKS] = {
        "strict_required_status_checks_policy": False, "do_not_enforce_on_create": False, **existing,
        _STATUS_CHECKS: required}


def _is_actions_check(check: dict) -> bool:
    return check.get("integration_id") == ACTIONS_APP_ID


def _foreign_checks(parameters: dict) -> list[dict]:
    return [check for check in parameters.get(_STATUS_CHECKS, []) if _is_foreign_check(check)]


def _is_foreign_check(check: dict) -> bool:
    return not _is_actions_check(check)


def foreign_check_names(ruleset: dict | None) -> list[str]:
    parameters = _existing_status_checks(ruleset["rules"] if ruleset else [])
    return [check["context"] for check in _foreign_checks(parameters)]


def _existing_status_checks(rules: list[dict]) -> dict:
    return next((rule.get("parameters") or {} for rule in rules if rule["type"] == _STATUS_CHECKS), {})


def ruleset_differences(existing: dict | None, desired: dict) -> list[Difference]:
    if existing is None:
        return [Difference("ruleset on the default branch", _ABSENT, f"create '{desired['name']}'")]
    current, wanted = _flatten(existing), _flatten(desired)
    return [Difference(f"ruleset {key}", _as_text(current.get(key, _ABSENT)), _as_text(wanted.get(key, _ABSENT)))
            for key in [*wanted, *(key for key in current if key not in wanted)]
            if current.get(key, _ABSENT) != wanted.get(key, _ABSENT)]


def _flatten(ruleset: dict) -> dict:
    flat = {"enforcement": ruleset["enforcement"], "bypass_actors": ruleset["bypass_actors"]}
    for rule in ruleset["rules"]:
        flat[f"rule {rule['type']}"] = "present"
        for name, value in (rule.get("parameters") or {}).items():
            flat[f"rule {rule['type']} {name}"] = _order_independent(name, value)
    return flat


def _order_independent(name: str, value):
    if name == _STATUS_CHECKS:
        return sorted(check["context"] for check in value)
    return sorted(value) if _is_text_list(value) else value


def _is_text_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _as_text(value) -> str:
    return value if isinstance(value, str) else json.dumps(value)
