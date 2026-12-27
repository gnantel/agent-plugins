"""Tests for the pull request creation hook with Antigravity's PreToolUse events, whose shape was captured from a real session."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from hook_repository import HOOK, assert_names_skills, git, record_review

HOOK_REGISTRATION = HOOK.with_name("hooks.json")
CREATE_PR = "gh pr create --title T"


def test_pr_creation_is_denied_without_a_review(repository: Path) -> None:
    result = run_hook_for_command(CREATE_PR, repository)
    decision = json.loads(result.stdout)
    assert (result.returncode, decision["decision"], result.stderr) == (0, "deny", "")
    assert_names_skills(decision["reason"])


def test_a_reviewed_commit_gets_no_output_so_permission_prompts_still_apply(repository: Path) -> None:
    record_review(repository)
    assert is_left_alone(run_hook_for_command(CREATE_PR, repository))


def test_unrelated_commands_get_no_output(repository: Path) -> None:
    assert is_left_alone(run_hook_for_command("git status", repository))


def test_cd_into_a_reviewed_worktree_allows_pr_creation(repository: Path, issue_worktree: Path) -> None:
    record_review(issue_worktree)
    assert is_left_alone(run_hook_for_command(f"cd {issue_worktree} && {CREATE_PR}", repository))


def test_the_working_directory_argument_decides_which_worktree_needs_the_review(repository: Path, issue_worktree: Path) -> None:
    record_review(repository)
    assert is_denied(run_hook_for_command(CREATE_PR, repository, Cwd=str(issue_worktree)))
    record_review(issue_worktree)
    git(repository, "commit", "-q", "--allow-empty", "-m", "Another change")
    assert is_left_alone(run_hook_for_command(CREATE_PR, repository, Cwd=str(issue_worktree)))


def run_hook_for_command(command: str, cwd: Path, **arguments: str) -> subprocess.CompletedProcess:
    return run_hook("run_command", {"CommandLine": command, "WaitMsBeforeAsync": 5000, **arguments}, cwd)


def test_mcp_pr_creation_is_denied_without_a_review(repository: Path) -> None:
    assert is_denied(run_hook_for_mcp_tool("create_pull_request", repository))


def test_other_mcp_tools_get_no_output(repository: Path) -> None:
    assert is_left_alone(run_hook_for_mcp_tool("list_pull_requests", repository))


def run_hook_for_mcp_tool(tool: str, cwd: Path) -> subprocess.CompletedProcess:
    return run_hook("call_mcp_tool", {"ServerName": "github", "ToolName": tool, "Arguments": {"title": "T"}}, cwd)


def test_a_file_that_only_mentions_pr_creation_gets_no_output(repository: Path) -> None:
    assert is_left_alone(run_hook("write_to_file", {"CodeContent": CREATE_PR}, repository))


@pytest.mark.parametrize("tool", ["Bash", "mcp__github__create_pull_request", "call_mcp_tool"])
def test_the_hook_is_registered_for_the_tools_that_create_pull_requests(tool: str) -> None:
    [group] = json.loads(HOOK_REGISTRATION.read_text())["hooks"]["PreToolUse"]
    assert re.fullmatch(group["matcher"], tool)


def run_hook(tool: str, arguments: dict, cwd: Path) -> subprocess.CompletedProcess:
    event = {"hookEventName": "PreToolUse", "cwd": str(cwd), "workspacePaths": [str(cwd)], "stepIdx": 2,
             "toolCall": {"id": "call_1", "name": tool, "args": arguments}}
    return subprocess.run([sys.executable, "-B", str(HOOK)], input=json.dumps(event), capture_output=True, text=True)


def is_denied(result: subprocess.CompletedProcess) -> bool:
    return result.returncode == 0 and json.loads(result.stdout)["decision"] == "deny"


def is_left_alone(result: subprocess.CompletedProcess) -> bool:
    return (result.returncode, result.stdout, result.stderr) == (0, "", "")
