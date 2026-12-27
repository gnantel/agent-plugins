"""PreToolUse hook for Claude Code and Antigravity that blocks pull request creation until the current commit has passed the branch review.

It is a guard rail against forgetting the review, not a security boundary: contrived commands are out of scope."""

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cli_tools import git as git_cli
from cli_tools.command import CommandFailed
from tool_call import ToolCall, read_tool_call

_REVIEW_MARKER = "pr-workflow-reviewed"
_COMMAND_START = r"(?:^|[;&|()`\n]|\{(?=\s))\s*(?:(?:then|do|else|elif|if|while|until|!)\s+)*"
_COMMAND_PREFIXES = r"(?:(?:command|env|exec|sudo|time|nohup|--|\"\"|-[uCS]\s+\S+|-(?![vV]\b)\w+)\s+|\w+=\S*\s+|\d*[<>]{1,2}&?\s*\S+\s+)*"
_GH_PR_CREATE = re.compile(_COMMAND_START + _COMMAND_PREFIXES + r"gh\s+pr\s+create\b")
_HEREDOC = r"(?<!<)<<(?!<)(?P<dash>-)?\s*(?P<quote>[\"']?)(?P<delimiter>[^\s'\"<>|&;()]+)(?P=quote)(?P<tail>[^\n]*)\n(?P<body>.*?)^(?(dash)\t*)(?P=delimiter)$"
_SINGLE_QUOTED = r"'[^']*'"
_DOUBLE_QUOTED = r"(?P<double>\"(?:\\.|\$\([^)]*\)|[^\"\\])*\")"
_ESCAPED_CHARACTER = r"\\."
_COMMENT = r"(?<![^\s;&|(])#[^\n]*"
_LITERALS = re.compile("|".join([_HEREDOC, _COMMENT, _SINGLE_QUOTED, _DOUBLE_QUOTED, _ESCAPED_CHARACTER]), re.DOTALL | re.MULTILINE)
_SUBSTITUTION = re.compile(r"(?<!\\)\$\(([^)]*)\)|`([^`]*)`")
_LEADING_CD = re.compile(r"""\s*cd\s+(?:"(?P<double>[^"]*)"|'(?P<single>[^']*)'|(?P<bare>[^\s;&|"'$`()]+))\s*(?:&&|;)""")

_BLOCK_MESSAGE = """\
Branch review required before creating a pull request.
Run the review-branch skill (pr-workflow:review-branch in Claude Code) on
this branch first (or submit-pr / pr-workflow:submit-pr, which runs it and
then creates the PR). Resolve the findings (or get the user's decision on
them) and commit. The review records the reviewed commit, which unblocks PR
creation."""


def main() -> None:
    call = read_tool_call(json.load(sys.stdin))
    if _is_pr_creation(call) and _is_unreviewed(_effective_working_directory(call)):
        call.refuse(_BLOCK_MESSAGE)


def _is_pr_creation(call: ToolCall) -> bool:
    return _is_gh_pr_create(call.shell_command) or "create_pull_request" in call.mcp_tool


def _is_gh_pr_create(command: str) -> bool:
    return bool(_GH_PR_CREATE.search(_executable_text(command)))


def _executable_text(command: str) -> str:
    return _strip_literals(_join_line_continuations(command))


def _join_line_continuations(command: str) -> str:
    return command.replace("\\\n", "")


def _strip_literals(command: str) -> str:
    stripped = _LITERALS.sub(_keep_executable_part, command)
    return command if stripped == command else _strip_literals(stripped)


def _keep_executable_part(literal: re.Match) -> str:
    if literal["delimiter"]:
        return "\n" + ("" if literal["quote"] else _substitutions_as_commands(literal["body"])) + "\n" + literal["tail"]
    if literal["double"]:
        return '""' + _substitutions_as_commands(literal["double"])
    return '""'


def _substitutions_as_commands(text: str) -> str:
    commands = [dollar_form or backtick_form for dollar_form, backtick_form in _SUBSTITUTION.findall(text)]
    return "".join(f";{command};" for command in commands)


def _effective_working_directory(call: ToolCall) -> str:
    target = _leading_cd_target(call.shell_command)
    if target is None:
        return call.working_directory
    target_directory = os.path.join(call.working_directory, os.path.expandvars(os.path.expanduser(target)))
    return target_directory if os.path.isdir(target_directory) else call.working_directory


def _leading_cd_target(command: str) -> str | None:
    match = _LEADING_CD.match(_join_line_continuations(command))
    if match is None:
        return None
    return match["double"] or match["single"] or match["bare"] or None


def _is_unreviewed(repo_dir: str) -> bool:
    head = _git(repo_dir, "rev-parse", "HEAD")
    return head is not None and _read_reviewed_commit(repo_dir) != head


def _git(repo_dir: str, *args: str) -> str | None:
    try:
        return git_cli.read(*args, cwd=repo_dir)
    except CommandFailed:
        return None


def _read_reviewed_commit(repo_dir: str) -> str | None:
    marker_path = _git(repo_dir, "rev-parse", "--path-format=absolute", "--git-path", _REVIEW_MARKER)
    try:
        with open(marker_path) as marker:
            return marker.read().strip()
    except (OSError, TypeError):
        return None


if __name__ == "__main__":
    main()
