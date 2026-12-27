"""Tests for check and apply against a stateful stand-in for GitHub."""

import pytest

from applying import apply_plan
from cli_tools.command import CommandFailed
from comparison import plan_changes
from conftest import REPOSITORY
from report import format_plan
from repository_state import read_state


def test_repository_meeting_the_standard_has_no_differences(github):
    assert format_plan(_plan()) == "No differences."


def test_missing_ruleset_is_created_with_the_standard_rules_and_the_ci_check(github):
    github.ruleset = None
    plan = _plan()
    apply_plan(REPOSITORY, plan)
    assert github.writes == [("POST", f"repos/{REPOSITORY}/rulesets")]
    assert _rule_types(github.ruleset) == ["deletion", "non_fast_forward", "required_linear_history", "pull_request",
                                           "copilot_code_review", "required_status_checks"]
    assert _contexts(github.ruleset) == ["check"]


def test_existing_ruleset_is_updated_and_keeps_rules_and_parameters_outside_the_standard(github):
    github.ruleset["rules"].append({"type": "required_signatures"})
    pull_request = _rule(github.ruleset, "pull_request")["parameters"]
    pull_request["required_approving_review_count"] = 1
    github.ruleset["bypass_actors"] = [{"actor_id": 5, "actor_type": "RepositoryRole"}]
    plan = _plan()
    assert [difference.setting for difference in plan.differences] == [
        "ruleset bypass_actors", "ruleset rule pull_request required_approving_review_count"]
    apply_plan(REPOSITORY, plan)
    assert github.writes == [("PUT", f"repos/{REPOSITORY}/rulesets/7")]
    assert "required_signatures" in _rule_types(github.ruleset)
    assert _rule(github.ruleset, "pull_request")["parameters"]["require_extra_approval_for_unattributed_changes"]
    assert _rule(github.ruleset, "pull_request")["parameters"]["required_approving_review_count"] == 0
    assert github.ruleset["bypass_actors"] == []


def test_second_apply_changes_nothing(github):
    github.settings["allow_merge_commit"] = True
    github.ruleset = None
    apply_plan(REPOSITORY, _plan())
    github.writes.clear()
    second = _plan()
    apply_plan(REPOSITORY, second)
    assert (format_plan(second), github.writes) == ("No differences.", [])


def test_merge_settings_that_differ_are_patched(github):
    github.settings["allow_merge_commit"] = True
    github.settings["delete_branch_on_merge"] = False
    plan = _plan()
    assert plan.repository_patch == {"delete_branch_on_merge": True, "allow_merge_commit": False}
    assert "allow_merge_commit: True -> False" in format_plan(plan)


def test_several_ci_jobs_including_matrix_combinations_are_all_required(github):
    github.check_names["merged"] = ["lint", "core (21)", "core (25)"]
    apply_plan(REPOSITORY, _plan())
    assert _contexts(github.ruleset) == ["core (21)", "core (25)", "lint"]


def test_required_check_that_ci_no_longer_reports_is_listed_and_removed(github):
    github.check_names["merged"] = ["lint"]
    plan = _plan()
    assert 'required_status_checks: ["check"] -> ["lint"]' in format_plan(plan)
    apply_plan(REPOSITORY, plan)
    assert _contexts(github.ruleset) == ["lint"]


def test_repository_without_ci_requires_no_checks(github):
    github.ruleset = None
    github.workflows_error = "gh: Not Found (HTTP 404)"
    plan = _plan()
    apply_plan(REPOSITORY, plan)
    assert "required_status_checks" not in _rule_types(github.ruleset)
    assert "Note: No CI checks required: no CI workflow" in format_plan(plan)


def test_open_pull_renaming_a_job_leaves_the_required_checks_alone(github):
    github.check_names["merged"] = ["install (macos-latest)"]
    github.open_pull(21, ["install (macos-latest, /bin/zsh)"])
    plan = _plan()
    apply_plan(REPOSITORY, plan)
    assert github.writes == []
    assert _contexts(github.ruleset) == ["check"]
    assert "Required checks left alone: open PR #21" in format_plan(plan)


def test_job_that_only_the_default_branch_reports_is_never_required(github):
    github.check_names["main"] = ["check", "release"]
    assert format_plan(_plan()) == "No differences."
    github.ruleset = None
    apply_plan(REPOSITORY, _plan())
    assert _contexts(github.ruleset) == ["check"]


def test_pull_merged_last_decides_even_when_an_older_one_was_updated_after_it(github):
    github.merged_pulls.insert(0, {"number": 2, "merged_at": "2026-11-01", "base": {"ref": "main"},
                                   "head": {"sha": "old"}})
    github.check_names["old"] = ["lint", "test"]
    assert format_plan(_plan()) == "No differences."


def test_pull_merged_into_another_branch_is_not_taken_for_the_default_branch(github):
    github.merged_pulls.insert(0, {"number": 3, "merged_at": "2026-12-20", "base": {"ref": "feature"},
                                   "head": {"sha": "stacked"}})
    github.check_names["stacked"] = ["other"]
    assert format_plan(_plan()) == "No differences."


def test_ruleset_that_excludes_the_default_branch_is_not_the_one_to_update(github):
    github.ruleset["conditions"]["ref_name"]["exclude"] = ["refs/heads/main"]
    plan = _plan()
    assert plan.ruleset_id is None
    assert "ruleset on the default branch: none -> create 'main'" in format_plan(plan)


def test_ruleset_with_a_wildcard_exclusion_is_not_the_one_to_update(github):
    github.ruleset["conditions"]["ref_name"]["exclude"] = ["refs/heads/*"]
    assert _plan().ruleset_id is None


def test_ruleset_that_also_covers_other_branches_is_not_the_one_to_update(github):
    github.ruleset["conditions"]["ref_name"]["include"] = ["~DEFAULT_BRANCH", "refs/heads/develop"]
    assert _plan().ruleset_id is None


def test_push_ruleset_without_branch_conditions_is_skipped(github):
    github.extra_rulesets.append({"id": 3, "target": "push", "conditions": None, "rules": []})
    assert format_plan(_plan()) == "No differences."


def test_invitation_without_an_invitee_account_is_listed_by_its_id(github):
    github.invitations.append({"id": 12, "invitee": None, "permissions": "write"})
    assert _plan().other_mergers == ("pending invitation for invitation 12",)


def test_repository_without_a_merged_pull_leaves_the_required_checks_alone(github):
    github.merged_pulls = []
    plan = _plan()
    assert "Required checks left alone: no merged PR" in format_plan(plan)
    assert plan.ruleset is None


def test_failed_workflow_lookup_other_than_not_found_stops_the_command(github):
    github.workflows_error = "gh: API rate limit exceeded (HTTP 403)"
    with pytest.raises(CommandFailed):
        read_state(REPOSITORY)


def test_required_check_from_another_service_is_kept_with_or_without_workflows(github):
    other = {"context": "deploy-preview", "integration_id": 99}
    _rule(github.ruleset, "required_status_checks")["parameters"]["required_status_checks"].append(other)
    github.check_names["merged"] = ["lint"]
    plan = _plan()
    apply_plan(REPOSITORY, plan)
    assert _contexts(github.ruleset) == ["deploy-preview", "lint"]
    assert "Required checks from other services kept as they are: deploy-preview" in format_plan(plan)
    github.workflows_error = "gh: Not Found (HTTP 404)"
    apply_plan(REPOSITORY, _plan())
    assert _contexts(github.ruleset) == ["deploy-preview"]


def test_private_repository_without_rulesets_still_gets_the_other_settings(github):
    github.rulesets_forbidden = "Upgrade to GitHub Pro or make this repository public (HTTP 403)"
    github.settings["allow_merge_commit"] = True
    plan = _plan()
    apply_plan(REPOSITORY, plan)
    assert github.writes == [("PATCH", f"repos/{REPOSITORY}")]
    assert "Note: Can't set the ruleset: Upgrade to GitHub Pro" in format_plan(plan)


def test_rate_limited_ruleset_lookup_stops_the_command(github):
    github.rulesets_forbidden = "API rate limit exceeded (HTTP 403)"
    with pytest.raises(CommandFailed):
        read_state(REPOSITORY)


def test_anyone_but_the_owner_who_can_merge_is_listed(github):
    github.collaborators.append({"login": "friend", "permissions": {"push": True}})
    github.collaborators.append({"login": "reader", "permissions": {"push": False}})
    github.invitations.append({"invitee": {"login": "invited"}, "permissions": "write"})
    github.keys += [{"title": "deploy", "read_only": False}, {"title": "readonly", "read_only": True}]
    assert _plan().other_mergers == ("collaborator friend", "pending invitation for invited", "deploy key deploy")


def _plan():
    return plan_changes(read_state(REPOSITORY))


def _rule(ruleset: dict, rule_type: str) -> dict:
    return next(rule for rule in ruleset["rules"] if rule["type"] == rule_type)


def _rule_types(ruleset: dict) -> list[str]:
    return [rule["type"] for rule in ruleset["rules"]]


def _contexts(ruleset: dict) -> list[str]:
    checks = _rule(ruleset, "required_status_checks")["parameters"]["required_status_checks"]
    return sorted(check["context"] for check in checks)
