"""Works out the CI checks a repository's pull requests report, which are the ones a ruleset may require.

Names come from the head of the PR merged last into the default branch, so jobs that run only on the default branch (releases, nightlies)
are never required. A matrix job reports one check per combination. If an open PR stops reporting one of the names,
a rename is under way and no name is safe to require.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from cli_tools import gh as gh_cli
from cli_tools.command import CommandFailed

ACTIONS_APP_ID = 15368
_PAGE_SIZE = 100
_NOT_CI_JOBS = {"copilot-pull-request-reviewer"}


@dataclass(frozen=True)
class _Check:
    name: str
    integration_id: int


@dataclass(frozen=True)
class CiChecks:
    checks: tuple[_Check, ...] | None
    reason: str = ""

    def is_unknown(self) -> bool:
        return self.checks is None


def find_ci_checks(repository: str, default_branch: str) -> CiChecks:
    if _has_no_workflows(repository):
        return CiChecks((), "no CI workflow")
    merged = _latest_merged_pull(repository, default_branch)
    if merged is None:
        return CiChecks(None, "no merged PR to take the job names from")
    on_merged_pull = _checks_of(repository, merged["head"]["sha"])
    if not on_merged_pull:
        return CiChecks(None, f"merged PR #{merged['number']} reported no check")
    return _checks_unless_renamed(repository, default_branch, on_merged_pull)


def _has_no_workflows(repository: str) -> bool:
    try:
        gh_cli.read_json("api", f"repos/{repository}/contents/.github/workflows")
    except CommandFailed as failure:
        if "HTTP 404" in failure.stderr:
            return True
        raise
    return False


def _latest_merged_pull(repository: str, default_branch: str) -> dict | None:
    closed = gh_cli.paginate(f"repos/{repository}/pulls?state=closed&per_page={_PAGE_SIZE}")
    merged = [pull for pull in closed if pull["merged_at"] and _targets(pull, default_branch)]
    return max(merged, key=lambda pull: pull["merged_at"], default=None)

def _targets(pull: dict, branch: str) -> bool:
    return pull["base"]["ref"] == branch


def _checks_of(repository: str, reference: str) -> tuple[_Check, ...]:
    pages = gh_cli.read_json("api", "--paginate", "--slurp",
                             f"repos/{repository}/commits/{reference}/check-runs?per_page={_PAGE_SIZE}")
    runs = [run for page in pages for run in page["check_runs"]]
    by_name = {run["name"]: _Check(run["name"], run["app"]["id"]) for run in runs if _is_ci_job(run)}
    return tuple(by_name.values())


def _is_ci_job(check_run: dict) -> bool:
    return check_run["app"]["id"] == ACTIONS_APP_ID and check_run["name"] not in _NOT_CI_JOBS


def _checks_unless_renamed(repository: str, default_branch: str, on_merged_pull: tuple[_Check, ...]) -> CiChecks:
    names = {check.name for check in on_merged_pull}
    for pull in _open_pulls(repository, default_branch):
        pull_names = {check.name for check in _checks_of(repository, pull["head"]["sha"])}
        if pull_names and names - pull_names:
            return CiChecks(None, f"open PR #{pull['number']} no longer reports {sorted(names - pull_names)}")
    return CiChecks(on_merged_pull)


def _open_pulls(repository: str, default_branch: str) -> list[dict]:
    open_pulls = gh_cli.paginate(f"repos/{repository}/pulls?state=open&per_page={_PAGE_SIZE}")
    return [pull for pull in open_pulls if _targets(pull, default_branch)]

