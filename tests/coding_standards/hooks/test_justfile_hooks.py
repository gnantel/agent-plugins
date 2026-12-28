"""Tests for the coding-standards Antigravity PostToolUse format-on-edit and Stop lint-on-stop hooks."""

import json
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

_HOOKS_DIR = Path(__file__).parents[3] / "plugins" / "coding-standards" / "hooks"
_FORMAT_HOOK = _HOOKS_DIR / "format_on_edit.py"
_LINT_HOOK = _HOOKS_DIR / "lint_on_stop.py"
_HOOK_CONFIG = _HOOKS_DIR / "antigravity.json"


@pytest.mark.parametrize("tool_name", ["edit_file", "write_file"])
def test_post_tool_use_formats_edited_file_via_just(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tool_name: str) -> None:
    log_file = _install_fake_tools(tmp_path, monkeypatch, recipes="fmt-files lint")
    repo = _create_repo(tmp_path / "repo", with_justfile=True)
    target = repo / "src" / "app.py"
    target.parent.mkdir()
    target.write_text("x=1\n")

    result = _run_hook(_FORMAT_HOOK, {
        "hookEventName": "PostToolUse", "cwd": str(repo),
        "toolCall": {"id": "call_1", "name": tool_name, "args": {"Path": str(target)}},
    })

    assert (result.returncode, json.loads(result.stdout), result.stderr) == (0, {}, "")
    assert log_file.read_text().splitlines() == ["just --summary", "just fmt-files src/app.py"]


def test_post_tool_use_uses_mise_exec_when_mise_toml_is_present(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_file = _install_fake_tools(tmp_path, monkeypatch, recipes="fmt-files")
    repo = _create_repo(tmp_path / "repo", with_justfile=True, with_mise=True)
    target = repo / "app.py"
    target.write_text("x=1\n")

    result = _run_hook(_FORMAT_HOOK, {
        "hookEventName": "PostToolUse", "cwd": str(repo),
        "toolCall": {"id": "call_1", "name": "edit_file", "args": {"Path": "app.py"}},
    })

    assert (result.returncode, json.loads(result.stdout)) == (0, {})
    assert log_file.read_text().splitlines() == ["mise exec -- just --summary", "just --summary", "mise exec -- just fmt-files app.py", "just fmt-files app.py"]


def test_post_tool_use_discovers_dot_justfile_and_stops_at_symlinked_git_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    log_file = _install_fake_tools(tmp_path, monkeypatch, recipes="fmt-files")
    dot_repo = _create_repo(tmp_path / "dot_repo", with_justfile=False)
    (dot_repo / ".justfile").write_text("fmt-files *f:\n    @true\n")
    (dot_repo / "app.py").write_text("x=1\n")
    inner_repo = _create_repo(tmp_path / "inner_repo", with_justfile=False)
    (inner_repo / "src").mkdir()
    (inner_repo / "src" / "other.py").write_text("y=2\n")
    (dot_repo / "linked").symlink_to(inner_repo / "src")

    _run_hook(_FORMAT_HOOK, {"cwd": str(dot_repo), "toolCall": {"name": "edit_file", "args": {"Path": "app.py"}}})
    _run_hook(_FORMAT_HOOK, {"cwd": str(dot_repo), "toolCall": {"name": "edit_file", "args": {"Path": str(dot_repo / "linked" / "other.py")}}})

    assert log_file.read_text().splitlines() == ["just --summary", "just fmt-files app.py"]


def test_uses_mise_exec_when_mise_toml_is_at_checkout_root_above_justfile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    log_file = _install_fake_tools(tmp_path, monkeypatch, recipes="fmt-files")
    repo = _create_repo(tmp_path / "repo", with_justfile=False, with_mise=True)
    service = repo / "service"
    service.mkdir()
    (service / "justfile").write_text("fmt-files *f:\n    @true\n")
    (service / "app.py").write_text("x=1\n")

    result = _run_hook(_FORMAT_HOOK, {"cwd": str(repo), "toolCall": {"name": "edit_file", "args": {"Path": "service/app.py"}}})

    assert (result.returncode, json.loads(result.stdout)) == (0, {})
    assert log_file.read_text().splitlines() == ["mise exec -- just --summary", "just --summary", "mise exec -- just fmt-files app.py", "just fmt-files app.py"]


def test_post_tool_use_is_noop_without_justfile_or_fmt_files_recipe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_file = _install_fake_tools(tmp_path, monkeypatch, recipes="lint")
    plain_repo = _create_repo(tmp_path / "plain", with_justfile=False)
    (plain_repo / "a.py").write_text("x=1\n")
    lint_only_repo = _create_repo(tmp_path / "lint_only", with_justfile=True)
    (lint_only_repo / "b.py").write_text("x=1\n")

    _run_hook(_FORMAT_HOOK, {"cwd": str(plain_repo), "toolCall": {"name": "edit_file", "args": {"Path": "a.py"}}})
    _run_hook(_FORMAT_HOOK, {"cwd": str(lint_only_repo), "toolCall": {"name": "edit_file", "args": {"Path": "b.py"}}})
    _run_hook(_FORMAT_HOOK, {"cwd": str(lint_only_repo), "error": "failed", "toolCall": {"name": "edit_file", "args": {"Path": "b.py"}}})

    assert log_file.read_text().splitlines() == ["just --summary"]


def test_stop_blocks_with_continue_decision_when_lint_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_file = _install_fake_tools(tmp_path, monkeypatch, recipes="fmt-files lint", lint_exit=1, lint_output="lint: bad code")
    repo = _create_repo(tmp_path / "repo", with_justfile=True, with_mise=True)

    result = _run_hook(_LINT_HOOK, {
        "hookEventName": "Stop", "cwd": str(repo), "continuationActive": False, "terminationReason": "NO_TOOL_CALL",
    })

    payload = json.loads(result.stdout)
    assert result.returncode == 0
    assert payload["decision"] == "continue"
    assert "lint: bad code" in payload["reason"]
    assert log_file.read_text().splitlines() == ["mise exec -- just --summary", "just --summary", "mise exec -- just lint", "just lint"]


def test_stop_allows_when_lint_passes_or_continuation_is_active(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_file = _install_fake_tools(tmp_path, monkeypatch, recipes="lint", lint_exit=0)
    repo = _create_repo(tmp_path / "repo", with_justfile=True)

    passed = _run_hook(_LINT_HOOK, {"hookEventName": "Stop", "cwd": str(repo), "continuationActive": False, "terminationReason": "NO_TOOL_CALL"})
    continued = _run_hook(_LINT_HOOK, {"hookEventName": "Stop", "cwd": str(repo), "continuationActive": True, "terminationReason": "NO_TOOL_CALL"})
    canceled = _run_hook(_LINT_HOOK, {"hookEventName": "Stop", "cwd": str(repo), "continuationActive": False, "terminationReason": "USER_CANCELED"})

    assert json.loads(passed.stdout) == {"decision": "allow"}
    assert json.loads(continued.stdout) == {"decision": "allow"}
    assert json.loads(canceled.stdout) == {"decision": "allow"}
    assert log_file.read_text().splitlines() == ["just --summary", "just lint"]


def test_stop_is_noop_without_justfile_or_lint_recipe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_file = _install_fake_tools(tmp_path, monkeypatch, recipes="fmt-files")
    plain_repo = _create_repo(tmp_path / "plain", with_justfile=False)
    fmt_only_repo = _create_repo(tmp_path / "fmt_only", with_justfile=True)

    plain_result = _run_hook(_LINT_HOOK, {"cwd": str(plain_repo), "continuationActive": False, "terminationReason": "NO_TOOL_CALL"})
    fmt_result = _run_hook(_LINT_HOOK, {"cwd": str(fmt_only_repo), "continuationActive": False, "terminationReason": "NO_TOOL_CALL"})

    assert json.loads(plain_result.stdout) == {"decision": "allow"}
    assert json.loads(fmt_result.stdout) == {"decision": "allow"}
    assert log_file.read_text().splitlines() == ["just --summary"]


def test_antigravity_hook_config_matches_edit_tools_and_uses_flat_stop_handlers() -> None:
    config = json.loads(_HOOK_CONFIG.read_text())["coding-standards"]
    [post_group] = config["PostToolUse"]
    assert re.fullmatch(post_group["matcher"], "edit_file")
    assert re.fullmatch(post_group["matcher"], "write_file")
    assert re.fullmatch(post_group["matcher"], "read_file") is None
    assert all("command" in handler and "hooks" not in handler for handler in config["Stop"])


def _install_fake_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, recipes: str,
                        lint_exit: int = 0, lint_output: str = "") -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    log_file = tmp_path / "calls.log"
    just_script = bin_dir / "just"
    just_script.write_text(
        f'#!/bin/sh\necho "just $*" >> "{log_file}"\n'
        f'if [ "$1" = "--summary" ]; then echo "{recipes}"; exit 0; fi\n'
        f'if [ "$1" = "lint" ]; then echo "{lint_output}" >&2; exit {lint_exit}; fi\n'
    )
    mise_script = bin_dir / "mise"
    mise_script.write_text(f'#!/bin/sh\necho "mise $*" >> "{log_file}"\nshift 2\nexec "$@"\n')
    for script in (just_script, mise_script):
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(bin_dir), prepend=":")
    return log_file


def _create_repo(repo: Path, with_justfile: bool, with_mise: bool = False) -> Path:
    repo.mkdir(parents=True, exist_ok=True)
    (repo / ".git").mkdir()
    if with_justfile:
        (repo / "justfile").write_text("default:\n    @true\n")
    if with_mise:
        (repo / ".mise.toml").write_text("[tools]\n")
    return repo


def _run_hook(hook: Path, event: dict) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(hook)], check=False, cwd=_HOOKS_DIR.parent,
                          input=json.dumps(event), capture_output=True, text=True)
