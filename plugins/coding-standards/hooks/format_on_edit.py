"""PostToolUse hook for Antigravity that formats edited files via `just fmt-files`."""

import json
from pathlib import Path

from justfile_runner import (
    find_justfile_root,
    read_hook_event,
    run_just_recipe,
)

_EDIT_TOOLS = frozenset({"edit_file", "write_file"})


def main() -> None:
    event = read_hook_event()
    if event is not None and _is_successful_edit(event):
        _format_edited_file(event)
    print(json.dumps({}))


def _is_successful_edit(event: dict) -> bool:
    if event.get("error"):
        return False
    tool_call = event.get("toolCall")
    return isinstance(tool_call, dict) and tool_call.get("name") in _EDIT_TOOLS


def _format_edited_file(event: dict) -> None:
    file_path = _resolve_edited_file(event)
    if file_path is None:
        return
    project_root = find_justfile_root(file_path.parent)
    if project_root is not None:
        run_just_recipe(project_root, "fmt-files", _relative_to_root(file_path, project_root))


def _resolve_edited_file(event: dict) -> Path | None:
    args = event["toolCall"].get("args")
    raw_path = args.get("Path") if isinstance(args, dict) else None
    if isinstance(raw_path, str) and raw_path.strip():
        file_path = _resolve_path(raw_path, event.get("cwd"))
        return file_path if file_path is not None and file_path.is_file() else None
    return None


def _resolve_path(raw_path: str, cwd: object) -> Path | None:
    candidate = Path(raw_path).expanduser()
    if candidate.is_absolute():
        return candidate.resolve()
    if isinstance(cwd, str) and cwd.strip():
        return (Path(cwd).expanduser() / candidate).resolve()
    return None


def _relative_to_root(file_path: Path, project_root: Path) -> str:
    try:
        return str(file_path.relative_to(project_root))
    except ValueError:
        return str(file_path)


if __name__ == "__main__":
    main()
