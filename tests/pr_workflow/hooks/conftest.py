"""Fixtures for the pull request creation hook: a repository with one commit, and a second worktree of it."""

from pathlib import Path

import pytest

from hook_repository import git


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "Initial commit")
    return tmp_path


@pytest.fixture
def issue_worktree(repository: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("worktrees") / "issue"
    git(repository, "worktree", "add", "-q", "-b", "issue", str(path))
    return path
