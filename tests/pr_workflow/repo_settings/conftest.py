"""Fixtures for repo-settings tests: a stateful stand-in for the GitHub API that records every write."""

import copy

import pytest

from cli_tools import gh
from cli_tools.command import CommandFailed

REPOSITORY = "owner/project"
JAVA_TOOLKIT_RULESET = {
    "id": 7, "name": "main", "target": "branch", "enforcement": "active", "bypass_actors": [],
    "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
    "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}, {"type": "required_linear_history"},
              {"type": "pull_request", "parameters": {
                  "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": True,
                  "require_code_owner_review": False, "require_last_push_approval": False,
                  "required_review_thread_resolution": True, "allowed_merge_methods": ["squash", "rebase"],
                  "require_extra_approval_for_unattributed_changes": True}},
              {"type": "copilot_code_review", "parameters": {"review_on_push": True, "review_draft_pull_requests": True}},
              {"type": "required_status_checks", "parameters": {
                  "strict_required_status_checks_policy": False, "do_not_enforce_on_create": False,
                  "required_status_checks": [{"context": "check", "integration_id": 15368}]}}]}


class FakeGitHub:
    def __init__(self) -> None:
        self.settings = {"default_branch": "main", "owner": {"login": "owner"}, "delete_branch_on_merge": True,
                         "allow_squash_merge": True, "allow_rebase_merge": True, "allow_merge_commit": False,
                         "squash_merge_commit_title": "PR_TITLE", "squash_merge_commit_message": "PR_BODY"}
        self.ruleset: dict | None = copy.deepcopy(JAVA_TOOLKIT_RULESET)
        self.extra_rulesets: list[dict] = []
        self.rulesets_forbidden = ""
        self.workflows_error = ""
        self.check_names: dict[str, list[str]] = {"main": ["check"], "merged": ["check"]}
        self.pulls: list[dict] = []
        self.merged_pulls = [{"number": 1, "merged_at": "2026-12-01", "base": {"ref": "main"}, "head": {"sha": "merged"}}]
        self.collaborators = [{"login": "owner", "permissions": {"push": True}}]
        self.invitations: list[dict] = []
        self.keys: list[dict] = []
        self.writes: list[tuple[str, str]] = []

    def open_pull(self, number: int, check_names: list[str]) -> None:
        self.pulls.append({"number": number, "base": {"ref": "main"}, "head": {"sha": f"pr{number}"}})
        self.check_names[f"pr{number}"] = check_names

    def read_json(self, *arguments: str, allow_failure: bool = False):
        path = arguments[-1].split("?")[0].removeprefix(f"repos/{REPOSITORY}")
        if path == "":
            return self.settings
        if path == "/contents/.github/workflows":
            if self.workflows_error:
                raise CommandFailed("gh api", self.workflows_error)
            return []
        if path.startswith("/rulesets/"):
            return next(r for r in [*self.extra_rulesets, self.ruleset] if r and f"/{r['id']}" in path)
        reference = path.split("/")[2]
        runs = [{"name": name, "app": {"slug": "github-actions", "id": 15368}}
                for name in self.check_names.get(reference, [])]
        return [{"check_runs": runs[:1]}, {"check_runs": runs[1:]}]

    def paginate(self, path: str) -> list[dict]:
        listings = {"pulls": self.merged_pulls if "state=closed" in path else self.pulls, "rulesets": [*self.extra_rulesets, *([self.ruleset] if self.ruleset else [])], "collaborators": self.collaborators,
                    "invitations": self.invitations, "keys": self.keys}
        name = path.rsplit("/", 1)[1].split("?")[0]
        if name == "rulesets" and self.rulesets_forbidden:
            raise CommandFailed("gh api", self.rulesets_forbidden)
        return listings[name]

    def send_json(self, method: str, path: str, payload: dict) -> None:
        self.writes.append((method, path))
        if path.endswith("/rulesets") or "/rulesets/" in path:
            self.ruleset = {"id": 7, **copy.deepcopy(payload)}
        else:
            self.settings.update(payload)


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    fake = FakeGitHub()
    monkeypatch.setattr(gh, "read_json", fake.read_json)
    monkeypatch.setattr(gh, "paginate", fake.paginate)
    monkeypatch.setattr(gh, "send_json", fake.send_json)
    return fake
