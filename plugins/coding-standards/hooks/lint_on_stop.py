"""Stop hook for Antigravity that runs `just lint` and requests continuation on failure."""

import json
import subprocess
from pathlib import Path
from typing import TypeGuard

from justfile_runner import find_justfile_root, read_hook_event, run_just_recipe

_MAX_OUTPUT_CHARS = 4000
_ALLOWED_TERMINATION_REASONS = frozenset({"", "NO_TOOL_CALL"})


def main() -> None:
    event = read_hook_event()
    response = _evaluate_stop(event) if event is not None else {"decision": "allow"}
    print(json.dumps(response))


def _evaluate_stop(event: dict) -> dict[str, str]:
    if _should_skip_lint(event):
        return {"decision": "allow"}
    workspace_dir = _workspace_directory(event)
    if workspace_dir is None:
        return {"decision": "allow"}
    project_root = find_justfile_root(workspace_dir)
    if project_root is None:
        return {"decision": "allow"}
    result = run_just_recipe(project_root, "lint")
    if result is None or result.returncode == 0:
        return {"decision": "allow"}
    return {"decision": "continue", "reason": _format_failure_reason(result)}


def _should_skip_lint(event: dict) -> bool:
    termination_reason = event.get("terminationReason", "")
    return bool(event.get("continuationActive")) or termination_reason not in _ALLOWED_TERMINATION_REASONS


def _workspace_directory(event: dict) -> Path | None:
    raw_cwd = event.get("cwd")
    if isinstance(raw_cwd, str) and raw_cwd.strip():
        return Path(raw_cwd).expanduser()
    workspace_paths = event.get("workspacePaths")
    if _has_workspace_entry(workspace_paths):
        return Path(workspace_paths[0]).expanduser()
    return None


def _has_workspace_entry(workspace_paths: object) -> TypeGuard[list[str]]:
    return isinstance(workspace_paths, list) and bool(workspace_paths) and isinstance(workspace_paths[0], str)


def _format_failure_reason(result: subprocess.CompletedProcess[str]) -> str:
    combined = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if not combined:
        return f"`just lint` failed with exit code {result.returncode}. Fix the lint errors before finishing."
    trimmed = combined[-_MAX_OUTPUT_CHARS:] if len(combined) > _MAX_OUTPUT_CHARS else combined
    return f"`just lint` failed (exit code {result.returncode}):\n{trimmed}"


if __name__ == "__main__":
    main()
