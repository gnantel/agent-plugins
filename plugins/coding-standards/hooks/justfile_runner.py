"""Discovers a checkout's justfile and runs recipes through mise when configured.

Antigravity invokes hook processes with the plugin directory as CWD, so callers pass paths from the hook payload instead of relying on the process directory."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

_JUSTFILE_NAMES = ("justfile", "Justfile", ".justfile")


def read_hook_event() -> dict | None:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def find_justfile_root(start_dir: Path) -> Path | None:
    return _find_ancestor_with(start_dir, _JUSTFILE_NAMES)


def _find_ancestor_with(start_dir: Path, filenames: tuple[str, ...]) -> Path | None:
    if _is_missing_dir(start_dir):
        return None
    resolved = start_dir.resolve()
    for directory in (resolved, *resolved.parents):
        if any((directory / name).is_file() for name in filenames):
            return directory
        if (directory / ".git").exists():
            return None
    return None


def _is_missing_dir(path: Path) -> bool:
    return not path.is_dir()


def run_just_recipe(project_root: Path, recipe: str, *args: str) -> subprocess.CompletedProcess[str] | None:
    if _lacks_recipe(project_root, recipe):
        return None
    command = _build_just_command(project_root, recipe, *args)
    if command is None:
        return None
    return _run_command(command, project_root)


def _lacks_recipe(project_root: Path, recipe: str) -> bool:
    summary_command = _build_just_command(project_root, "--summary")
    if summary_command is None:
        return True
    result = _run_command(summary_command, project_root)
    return result is None or result.returncode != 0 or recipe not in result.stdout.split()


def _build_just_command(project_root: Path, *args: str) -> list[str] | None:
    if _has_mise_config(project_root) and shutil.which("mise"):
        return ["mise", "exec", "--", "just", *args]
    if shutil.which("just"):
        return ["just", *args]
    return None


def _has_mise_config(project_root: Path) -> bool:
    return _find_ancestor_with(project_root, (".mise.toml",)) is not None


def _run_command(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(command, check=False, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    except OSError:
        return None
