"""Reads a repository's current settings from GitHub: merge options, the default-branch ruleset, CI checks and who can merge. Read-only."""

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ci_jobs import CiChecks, find_ci_checks
from cli_tools import gh as gh_cli
from cli_tools.command import CommandFailed

_DEFAULT_BRANCH_TOKEN = "~DEFAULT_BRANCH"
_MERGE_PERMISSIONS = {"write", "maintain", "admin"}


@dataclass(frozen=True)
class RepositoryState:
    settings: dict
    ruleset: dict | None
    rulesets_unavailable: str
    ci: CiChecks
    other_mergers: tuple[str, ...]

    def can_set_ruleset(self) -> bool:
        return self.rulesets_unavailable == ""


def read_state(repository: str) -> RepositoryState:
    settings = gh_cli.read_json("api", f"repos/{repository}")
    ruleset, unavailable = _read_default_branch_ruleset(repository, settings["default_branch"])
    ci = find_ci_checks(repository, settings["default_branch"])
    return RepositoryState(settings, ruleset, unavailable, ci, _other_mergers(repository, settings["owner"]["login"]))


def _read_default_branch_ruleset(repository: str, default_branch: str) -> tuple[dict | None, str]:
    try:
        listing = gh_cli.paginate(f"repos/{repository}/rulesets?includes_parents=false")
    except CommandFailed as failure:
        if _is_plan_upgrade_refusal(failure):
            return None, failure.stderr
        raise
    details = (gh_cli.read_json("api", f"repos/{repository}/rulesets/{summary['id']}") for summary in listing)
    return next((ruleset for ruleset in details if _targets_default_branch(ruleset, default_branch)), None), ""


def _is_plan_upgrade_refusal(failure: CommandFailed) -> bool:
    return "HTTP 403" in failure.stderr and "Upgrade to GitHub" in failure.stderr


def _targets_default_branch(ruleset: dict, default_branch: str) -> bool:
    if ruleset["target"] != "branch":
        return False
    ref_name = ruleset["conditions"]["ref_name"]
    reference = f"refs/heads/{default_branch}"
    return _includes_only(ref_name["include"], reference) and _has_no_exclusion_covering(ref_name["exclude"], reference)


def _includes_only(patterns: list[str], reference: str) -> bool:
    return bool(patterns) and all(pattern in (_DEFAULT_BRANCH_TOKEN, reference) for pattern in patterns)


def _has_no_exclusion_covering(patterns: list[str], reference: str) -> bool:
    return _lacks_default_branch(patterns, reference) and _has_no_wildcard(patterns)


def _lacks_default_branch(patterns: list[str], reference: str) -> bool:
    return not _names_default_branch(patterns, reference)


def _names_default_branch(patterns: list[str], reference: str) -> bool:
    return any(pattern == _DEFAULT_BRANCH_TOKEN or pattern == reference for pattern in patterns)


def _has_no_wildcard(patterns: list[str]) -> bool:
    return not any(_is_wildcard(pattern) for pattern in patterns)


def _is_wildcard(pattern: str) -> bool:
    return any(character in pattern for character in "*?[")


def _other_mergers(repository: str, owner: str) -> tuple[str, ...]:
    collaborators = gh_cli.paginate(f"repos/{repository}/collaborators")
    invitations = gh_cli.paginate(f"repos/{repository}/invitations")
    keys = gh_cli.paginate(f"repos/{repository}/keys")
    mergers = [f"collaborator {person['login']}" for person in collaborators
               if person["permissions"]["push"] and person["login"] != owner]
    mergers += [f"pending invitation for {_invitee_name(invite)}" for invite in invitations
                if invite["permissions"] in _MERGE_PERMISSIONS]
    mergers += [f"deploy key {key['title']}" for key in keys if _is_writable(key)]
    return tuple(mergers)


def _invitee_name(invitation: dict) -> str:
    return (invitation["invitee"] or {}).get("login") or f"invitation {invitation['id']}"


def _is_writable(deploy_key: dict) -> bool:
    return not deploy_key["read_only"]
