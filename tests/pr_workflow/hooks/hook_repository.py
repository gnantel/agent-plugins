"""Shared by the tests of the pull request creation hook: where the hook is, and how to commit and record a review in a test repository."""

import re
import subprocess
from pathlib import Path

HOOK = Path(__file__).parents[3] / "plugins" / "pr-workflow" / "hooks" / "require_branch_review.py"


def record_review(directory: Path) -> None:
    marker = git(directory, "rev-parse", "--path-format=absolute", "--git-path", "pr-workflow-reviewed")
    Path(marker).write_text(git(directory, "rev-parse", "HEAD") + "\n")


def assert_names_skills(message: str) -> None:
    for skill in ("review-branch", "submit-pr"):
        assert re.search(rf"(?<!pr-workflow:){skill}", message)
        assert f"pr-workflow:{skill}" in message


def git(directory: Path, *arguments: str) -> str:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    return subprocess.run(["git", "-C", str(directory), *identity, *arguments],
                          capture_output=True, text=True, check=True).stdout.strip()
