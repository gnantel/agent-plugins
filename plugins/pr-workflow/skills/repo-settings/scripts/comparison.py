"""Compares a repository's state with the standard set and returns the plan; reads and writes nothing."""

import json
from pathlib import Path

from plan import Difference, Plan
from repository_state import RepositoryState
from ruleset_plan import desired_ruleset, foreign_check_names, ruleset_differences

_STANDARD = Path(__file__).with_name("standard.json")


def plan_changes(state: RepositoryState) -> Plan:
    standard = json.loads(_STANDARD.read_text())
    patch = {name: value for name, value in standard["repository"].items() if state.settings[name] != value}
    differences = [Difference(name, str(state.settings[name]), str(value)) for name, value in patch.items()]
    ruleset = None
    if state.can_set_ruleset():
        ruleset = desired_ruleset(state.ruleset, standard["ruleset"], state.ci)
        differences += ruleset_differences(state.ruleset, ruleset)
    ruleset_id = state.ruleset["id"] if state.ruleset else None
    return Plan(tuple(differences), _notes(state), state.other_mergers, patch, _ruleset_if_it_differs(ruleset, differences), ruleset_id)


def _notes(state: RepositoryState) -> tuple[str, ...]:
    notes = []
    if unavailable_reason := state.rulesets_unavailable:
        notes.append(f"Can't set the ruleset: {unavailable_reason}")
    elif state.ci.is_unknown():
        notes.append(f"Required checks left alone: {state.ci.reason}")
    elif not state.ci.checks:
        notes.append(f"No CI checks required: {state.ci.reason}")
    if foreign := foreign_check_names(state.ruleset):
        notes.append(f"Required checks from other services kept as they are: {', '.join(foreign)}")
    return tuple(notes)


def _ruleset_if_it_differs(ruleset: dict | None, differences: list[Difference]) -> dict | None:
    return ruleset if any(difference.setting.startswith("ruleset") for difference in differences) else None
