"""Stages plugins into an Antigravity-ready directory with mapped model tiers, translated tool lists, native manifests, and root hooks.

Antigravity rejects Claude model names like `sonnet` during strict validation, rejects Claude tool names like `Read` at agent launch, and ignores `hooks/hooks.json` once a native root `plugin.json` is present, so staging translates them without altering the Claude Code source layout."""

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

_ANTIGRAVITY_MODEL_TIERS = frozenset({"flash_lite", "flash", "pro", "inherit"})
_DEFAULT_MODEL_MAP = {"haiku": "flash_lite", "sonnet": "flash", "opus": "pro", "inherit": "inherit"}
_CLAUDE_TOOL_MAP = {"Read": "read_file", "Bash": "run_command"}
_DROPPED_CLAUDE_TOOLS = frozenset({"Grep", "Glob"})
_IGNORED_NAMES = frozenset({"__pycache__", ".pytest_cache", "evals", ".claude-plugin"})
_REPOSITORY_URL = "https://github.com/gnantel/agent-plugins"
_FRONTMATTER_RE = re.compile(r"\A(---\r?\n)(.*?)(\r?\n---(?:\r?\n|\Z))", re.DOTALL)
_MODEL_LINE_RE = re.compile(r"^(model:\s*)([^\s#]+)([ \t]*(?:#.*)?)$", re.MULTILINE)
_TOOLS_LINE_RE = re.compile(r"^(tools:[ \t]*)([^\r\n#]+?)([ \t]*(?:#.*)?)$", re.MULTILINE)

_PLUGIN_METADATA: dict[str, dict[str, object]] = {
    "coding-standards": {
        "displayName": "Coding Standards",
        "suggestedPrompts": ["Review my changes against coding standards", "Check this file for style and structure issues", "Find duplicate logic in my branch"],
    },
    "pr-workflow": {
        "displayName": "PR Workflow",
        "suggestedPrompts": ["Review this branch with review-branch", "Create or split a leaf issue for this task", "Submit a pull request with submit-pr"],
    },
    "operational-readiness": {
        "displayName": "Operational Readiness",
        "suggestedPrompts": ["Review this service change for operational readiness", "Check metrics, logging, and tracing in my diff", "Check resilience and feature gating for external calls"],
    },
    "spring-boot": {
        "displayName": "Spring Boot",
        "suggestedPrompts": ["Review my Spring Boot changes", "Check Spring configuration and bean wiring", "Verify constructor injection and import boundaries"],
    },
}


def main(arguments: list[str] | None = None) -> int:
    options = _parse_arguments(arguments)
    try:
        model_map = _build_model_map(options.model_map)
        staged_plugin_dirs = _stage_plugins(options.source, options.output, model_map)
        if options.validate:
            _run_agy("validate", staged_plugin_dirs, "--strict")
        if options.install:
            _run_agy("install", staged_plugin_dirs)
    except (ValueError, FileNotFoundError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


def _parse_arguments(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("plugins"), help="Directory containing source plugins.")
    parser.add_argument("--output", type=Path, default=Path("dist"), help="Staging output directory.")
    parser.add_argument("--model-map", action="append", default=[], help="Override a Claude model tier as CLAUDE=TIER (e.g. sonnet=pro).")
    parser.add_argument("--validate", action="store_true", help="Run `agy plugin validate --strict` on staged plugins.")
    parser.add_argument("--install", action="store_true", help="Run `agy plugin install` on staged plugins.")
    return parser.parse_args(arguments)


def _build_model_map(overrides: list[str]) -> dict[str, str]:
    mapping = dict(_DEFAULT_MODEL_MAP)
    for entry in overrides:
        raw_claude_model, separator, raw_tier = entry.partition("=")
        claude_model, antigravity_tier = raw_claude_model.strip(), raw_tier.strip()
        if _is_invalid_model_override(claude_model, separator):
            raise ValueError(f"Expected CLAUDE=TIER model mapping, got {entry!r}")
        if antigravity_tier not in _ANTIGRAVITY_MODEL_TIERS:
            allowed = ", ".join(sorted(_ANTIGRAVITY_MODEL_TIERS))
            raise ValueError(f"Unsupported Antigravity model tier {antigravity_tier!r}; expected one of: {allowed}")
        mapping[claude_model] = antigravity_tier
    return mapping


def _is_invalid_model_override(claude_model: str, separator: str) -> bool:
    return separator == "" or claude_model == ""


def _stage_plugins(source_root: Path, output_root: Path, model_map: Mapping[str, str]) -> list[Path]:
    source_dirs = _plugin_source_dirs(source_root)
    _validate_output_root(source_root, output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    _prune_stale_plugins(output_root, {source_dir.name for source_dir in source_dirs})
    return [_stage_plugin(source_dir, output_root / source_dir.name, model_map) for source_dir in source_dirs]


def _plugin_source_dirs(source_root: Path) -> list[Path]:
    if _is_missing_dir(source_root):
        raise FileNotFoundError(f"Source directory does not exist: {source_root}")
    plugin_dirs = [entry for entry in sorted(source_root.iterdir()) if _is_plugin_dir(entry)]
    if not plugin_dirs:
        raise ValueError(f"No plugins found under {source_root}")
    return plugin_dirs


def _is_missing_dir(path: Path) -> bool:
    return not path.is_dir()


def _is_plugin_dir(path: Path) -> bool:
    return path.is_dir() and (path / ".claude-plugin" / "plugin.json").is_file()


def _validate_output_root(source_root: Path, output_root: Path) -> None:
    if _paths_overlap(source_root.resolve(), output_root.resolve()):
        raise ValueError(f"Output directory {output_root} must not overlap source directory {source_root}")


def _paths_overlap(first: Path, second: Path) -> bool:
    return first.is_relative_to(second) or second.is_relative_to(first)


def _prune_stale_plugins(output_root: Path, active_names: set[str]) -> None:
    for entry in output_root.iterdir():
        if _is_stale_staged_plugin(entry, active_names):
            shutil.rmtree(entry)


def _is_stale_staged_plugin(entry: Path, active_names: set[str]) -> bool:
    return entry.is_dir() and entry.name not in active_names and (entry / "plugin.json").is_file()


def _stage_plugin(source_dir: Path, target_dir: Path, model_map: Mapping[str, str]) -> Path:
    _copy_plugin_tree(source_dir, target_dir)
    _write_antigravity_manifest(source_dir, target_dir)
    _rewrite_agents(target_dir / "agents", model_map)
    _write_root_hooks(source_dir, target_dir)
    return target_dir


def _copy_plugin_tree(source_dir: Path, target_dir: Path) -> None:
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(source_dir, target_dir, ignore=_build_ignore_filter(source_dir))


def _build_ignore_filter(source_dir: Path) -> Callable[[str, list[str]], set[str]]:
    hooks_dir = source_dir / "hooks"

    def _ignored_entries(directory: str, entries: list[str]) -> set[str]:
        ignored = {name for name in entries if name in _IGNORED_NAMES or name.endswith(".pyc")}
        if Path(directory) == hooks_dir:
            ignored |= {"hooks.json", "antigravity.json"} & set(entries)
        return ignored

    return _ignored_entries


def _write_antigravity_manifest(source_dir: Path, target_dir: Path) -> None:
    claude_manifest = json.loads((source_dir / ".claude-plugin" / "plugin.json").read_text())
    name = claude_manifest["name"]
    metadata = _PLUGIN_METADATA.get(name, {})
    manifest: dict[str, object] = {
        "name": name,
        "displayName": metadata.get("displayName", name.replace("-", " ").title()),
        "version": claude_manifest["version"],
        "description": claude_manifest["description"],
        "repository": _REPOSITORY_URL,
    }
    raw_author = claude_manifest.get("author")
    author = raw_author.get("name") if isinstance(raw_author, dict) else raw_author
    if isinstance(author, str) and author:
        manifest["author"] = author
    if (target_dir / "assets" / "logo.svg").is_file():
        manifest["logo"] = "assets/logo.svg"
    prompts = metadata.get("suggestedPrompts")
    if isinstance(prompts, list) and prompts:
        manifest["suggestedPrompts"] = prompts[:3]
    (target_dir / "plugin.json").write_text(json.dumps(manifest, indent=2) + "\n")


def _rewrite_agents(agents_dir: Path, model_map: Mapping[str, str]) -> None:
    if _is_missing_dir(agents_dir):
        return
    for agent_path in sorted(agents_dir.glob("*.md")):
        agent_path.write_text(_rewrite_agent_frontmatter(agent_path.read_text(), model_map, agent_path))


def _rewrite_agent_frontmatter(text: str, model_map: Mapping[str, str], agent_path: Path) -> str:
    match = _FRONTMATTER_RE.match(text)
    if match is None:
        return text
    frontmatter = _rewrite_frontmatter_line(
        match.group(2),
        _MODEL_LINE_RE,
        lambda raw_value: _resolve_model_tier(raw_value, model_map, agent_path),
    )
    frontmatter = _rewrite_frontmatter_line(frontmatter, _TOOLS_LINE_RE, _translate_tools_list)
    return f"{match.group(1)}{frontmatter}{match.group(3)}{text[match.end():]}"


def _rewrite_frontmatter_line(
    frontmatter: str, pattern: re.Pattern[str], translate_value: Callable[[str], str]
) -> str:
    return pattern.sub(
        lambda line_match: f"{line_match.group(1)}{translate_value(line_match.group(2))}{line_match.group(3)}",
        frontmatter,
    )


def _resolve_model_tier(raw_value: str, model_map: Mapping[str, str], agent_path: Path) -> str:
    model_name = raw_value.strip("\"'")
    if model_name in model_map:
        return model_map[model_name]
    if model_name in _ANTIGRAVITY_MODEL_TIERS:
        return model_name
    raise ValueError(f"Unmapped model {model_name!r} in {agent_path}")


def _translate_tools_list(raw_value: str) -> str:
    stripped = raw_value.strip()
    inner = stripped[1:-1] if _is_bracketed_list(stripped) else stripped
    raw_tools = [token.strip().strip("\"'") for token in inner.split(",")]
    translated = [_CLAUDE_TOOL_MAP.get(tool, tool) for tool in raw_tools if tool and tool not in _DROPPED_CLAUDE_TOOLS]
    return f"[{', '.join(dict.fromkeys(translated))}]"


def _is_bracketed_list(value: str) -> bool:
    return value.startswith("[") and value.endswith("]")


def _write_root_hooks(source_dir: Path, target_dir: Path) -> None:
    antigravity_hooks_path = source_dir / "hooks" / "antigravity.json"
    if antigravity_hooks_path.is_file():
        shutil.copyfile(antigravity_hooks_path, target_dir / "hooks.json")
        return
    claude_hooks_path = source_dir / "hooks" / "hooks.json"
    if _is_missing_file(claude_hooks_path):
        return
    claude_hooks = json.loads(claude_hooks_path.read_text())["hooks"]
    antigravity_hooks = {event: [_translate_hook_group(group) for group in groups] for event, groups in claude_hooks.items()}
    (target_dir / "hooks.json").write_text(json.dumps({source_dir.name: antigravity_hooks}, indent=2) + "\n")


def _is_missing_file(path: Path) -> bool:
    return not path.is_file()


def _translate_hook_group(group: dict) -> dict:
    hooks = [{**hook, **({"command": hook["command"].replace("${CLAUDE_PLUGIN_ROOT}", ".")} if "command" in hook else {})}
             for hook in group.get("hooks", [])]
    if "matcher" in group:
        return {"matcher": _translate_matcher(group["matcher"]), "hooks": hooks}
    return {"hooks": hooks}


def _translate_matcher(matcher: str) -> str:
    tokens = ["run_command" if token == "Bash" else token for token in matcher.split("|") if _is_non_mcp_token(token)]
    return "|".join(dict.fromkeys(tokens))


def _is_non_mcp_token(token: str) -> bool:
    return not token.startswith("mcp__")


def _run_agy(subcommand: str, plugin_dirs: list[Path], *extra_args: str) -> None:
    for plugin_dir in plugin_dirs:
        subprocess.run(["agy", "plugin", subcommand, *extra_args, str(plugin_dir)], check=True)


if __name__ == "__main__":
    sys.exit(main())
