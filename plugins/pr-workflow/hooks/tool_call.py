"""The tool call a PreToolUse hook is asked about, read from either Claude Code's or Antigravity's event, with the way that agent expects a refusal.

Antigravity lets a call through when a hook exits with an error, so a refusal there is a decision on stdout and exit code 0. A call that may go ahead gets no output: an explicit "allow" could skip Antigravity's own permission prompt."""

import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass

_CLAUDE_CODE_BLOCKED_EXIT_CODE = 2


@dataclass(frozen=True)
class ToolCall:
    shell_command: str
    mcp_tool: str
    working_directory: str
    refuse: Callable[[str], None]


def read_tool_call(event: dict) -> ToolCall:
    return _from_antigravity(event) if "toolCall" in event else _from_claude_code(event)


def _from_antigravity(event: dict) -> ToolCall:
    name, arguments = event["toolCall"].get("name"), event["toolCall"].get("args", {})
    return ToolCall(
        shell_command=arguments.get("CommandLine", "") if name == "run_command" else "",
        mcp_tool=arguments.get("ToolName", "") if name == "call_mcp_tool" else "",
        working_directory=os.path.join(event.get("cwd", "."), arguments.get("Cwd", "")),
        refuse=_refuse_in_antigravity)


def _refuse_in_antigravity(reason: str) -> None:
    print(json.dumps({"decision": "deny", "reason": reason}))


def _from_claude_code(event: dict) -> ToolCall:
    name = event.get("tool_name", "")
    return ToolCall(
        shell_command=event.get("tool_input", {}).get("command", "") if name == "Bash" else "",
        mcp_tool=name if name.startswith("mcp__") else "",
        working_directory=event.get("cwd", "."),
        refuse=_refuse_in_claude_code)


def _refuse_in_claude_code(reason: str) -> None:
    print(reason, file=sys.stderr)
    sys.exit(_CLAUDE_CODE_BLOCKED_EXIT_CODE)
