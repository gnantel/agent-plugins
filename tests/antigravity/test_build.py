"""Tests staging plugins for Antigravity, model tier mapping, root hooks translation, and CLI validation."""

import json
import shutil
import stat
from pathlib import Path

import pytest
from build import main


def test_stages_native_manifest_logo_and_drops_claude_only_files(tmp_path):
    source, output = _setup_workspace(tmp_path)
    _create_plugin(source, "coding-standards", author={"name": "gnantel"}, with_logo=True, with_evals=True)

    assert main(["--source", str(source), "--output", str(output)]) == 0

    staged = output / "coding-standards"
    manifest = json.loads((staged / "plugin.json").read_text())
    assert manifest["name"] == "coding-standards"
    assert manifest["displayName"] == "Coding Standards"
    assert manifest["author"] == "gnantel"
    assert manifest["logo"] == "assets/logo.svg"
    assert len(manifest["suggestedPrompts"]) == 3
    assert (staged / ".claude-plugin").exists() is False
    assert (staged / "evals").exists() is False


def test_maps_sonnet_to_flash_by_default_and_leaves_body_untouched(tmp_path):
    source, output = _setup_workspace(tmp_path)
    plugin = _create_plugin(source, "spring-boot")
    _write_agent(plugin, "spring-reviewer.md", "sonnet # reviewer tier", body="Mention model: sonnet in body.\n")

    assert main(["--source", str(source), "--output", str(output)]) == 0

    staged_agent = (output / "spring-boot" / "agents" / "spring-reviewer.md").read_text()
    assert "\nmodel: flash # reviewer tier\n" in staged_agent
    assert "Mention model: sonnet in body." in staged_agent


def test_allows_overriding_model_tier_mapping(tmp_path):
    source, output = _setup_workspace(tmp_path)
    plugin = _create_plugin(source, "spring-boot")
    _write_agent(plugin, "spring-reviewer.md", "sonnet")

    assert main(["--source", str(source), "--output", str(output), "--model-map", "sonnet=pro"]) == 0
    assert "\nmodel: pro\n" in (output / "spring-boot" / "agents" / "spring-reviewer.md").read_text()


def test_translates_claude_tools_and_preserves_claude_source(tmp_path):
    source, output = _setup_workspace(tmp_path)
    plugin = _create_plugin(source, "coding-standards")
    _write_agent(
        plugin,
        "structure-reviewer.md",
        "sonnet",
        tools="[Read, Grep, Glob, Bash] # read-only",
        body="Body tools: [Read, Grep, Glob, Bash].\n",
    )

    assert main(["--source", str(source), "--output", str(output)]) == 0

    source_agent = (plugin / "agents" / "structure-reviewer.md").read_text()
    staged_agent = (output / "coding-standards" / "agents" / "structure-reviewer.md").read_text()
    assert "\ntools: [Read, Grep, Glob, Bash] # read-only\n" in source_agent
    assert "\ntools: [read_file, run_command] # read-only\n" in staged_agent
    assert "Body tools: [Read, Grep, Glob, Bash]." in staged_agent


def test_deduplicates_translated_tools_and_preserves_valid_antigravity_tools(tmp_path):
    source, output = _setup_workspace(tmp_path)
    plugin = _create_plugin(source, "coding-standards")
    _write_agent(plugin, "docs-reviewer.md", "sonnet", tools="[Read, read_file, Bash, run_command, search_web]")

    assert main(["--source", str(source), "--output", str(output)]) == 0

    staged_agent = (output / "coding-standards" / "agents" / "docs-reviewer.md").read_text()
    assert "\ntools: [read_file, run_command, search_web]\n" in staged_agent


def test_rejects_invalid_model_tier_override(tmp_path, capsys):
    source, output = _setup_workspace(tmp_path)
    _create_plugin(source, "spring-boot")

    assert main(["--source", str(source), "--output", str(output), "--model-map", "sonnet=helium"]) == 1
    assert "Unsupported Antigravity model tier" in capsys.readouterr().err


def test_rejects_overlapping_source_and_output_without_deleting_plugins(tmp_path, capsys):
    source, _ = _setup_workspace(tmp_path)
    plugin = _create_plugin(source, "spring-boot")

    assert main(["--source", str(source), "--output", str(source)]) == 1
    assert "must not overlap" in capsys.readouterr().err
    assert (plugin / ".claude-plugin" / "plugin.json").is_file()


def test_prunes_stale_staged_plugins_removed_from_source(tmp_path):
    source, output = _setup_workspace(tmp_path)
    _create_plugin(source, "coding-standards")
    stale = _create_plugin(source, "spring-boot")

    assert main(["--source", str(source), "--output", str(output)]) == 0
    assert (output / "spring-boot").is_dir()

    shutil.rmtree(stale)
    assert main(["--source", str(source), "--output", str(output)]) == 0
    assert (output / "spring-boot").exists() is False
    assert (output / "coding-standards").is_dir()


def test_translates_hooks_to_root_hooks_json_and_omits_claude_hooks_json(tmp_path):
    source, output = _setup_workspace(tmp_path)
    plugin = _create_plugin(source, "pr-workflow")
    hooks_dir = plugin / "hooks"
    hooks_dir.mkdir()
    (hooks_dir / "require_branch_review.py").write_text("print('ok')\n")
    (hooks_dir / "hooks.json").write_text(json.dumps({
        "hooks": {"PreToolUse": [{"matcher": "Bash|mcp__.*create_pull_request.*|call_mcp_tool",
                                  "hooks": [{"type": "command", "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/require_branch_review.py"', "timeout": 10}]}]}
    }))

    assert main(["--source", str(source), "--output", str(output)]) == 0

    staged = output / "pr-workflow"
    assert (staged / "hooks" / "hooks.json").exists() is False
    assert (staged / "hooks" / "require_branch_review.py").is_file()
    assert json.loads((staged / "hooks.json").read_text()) == {
        "pr-workflow": {"PreToolUse": [{"matcher": "run_command|call_mcp_tool",
                                        "hooks": [{"type": "command", "command": 'python3 "./hooks/require_branch_review.py"', "timeout": 10}]}]}
    }


def test_stages_antigravity_native_hooks_json_to_root_and_omits_source_config(tmp_path):
    source, output = _setup_workspace(tmp_path)
    plugin = _create_plugin(source, "coding-standards")
    hooks_dir = plugin / "hooks"
    hooks_dir.mkdir()
    (hooks_dir / "lint_on_stop.py").write_text("print('ok')\n")
    native_hooks = {"coding-standards": {"Stop": [{"type": "command", "command": "python3 ./hooks/lint_on_stop.py", "timeout": 60}]}}
    (hooks_dir / "antigravity.json").write_text(json.dumps(native_hooks))

    assert main(["--source", str(source), "--output", str(output)]) == 0

    staged = output / "coding-standards"
    assert (staged / "hooks" / "antigravity.json").exists() is False
    assert (staged / "hooks" / "lint_on_stop.py").is_file()
    assert json.loads((staged / "hooks.json").read_text()) == native_hooks


def test_validate_and_install_invoke_agy_cli_for_each_staged_plugin(tmp_path, monkeypatch):
    source, output = _setup_workspace(tmp_path)
    _create_plugin(source, "coding-standards")
    _create_plugin(source, "spring-boot")
    log_file = _install_fake_agy(tmp_path, monkeypatch)

    exit_code = main(["--source", str(source), "--output", str(output), "--validate", "--install"])

    assert exit_code == 0
    assert log_file.read_text().splitlines() == [
        f"plugin validate --strict {output / 'coding-standards'}",
        f"plugin validate --strict {output / 'spring-boot'}",
        f"plugin install {output / 'coding-standards'}",
        f"plugin install {output / 'spring-boot'}",
    ]


def _install_fake_agy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log_file = tmp_path / "agy.log"
    agy_script = bin_dir / "agy"
    agy_script.write_text(f'#!/bin/sh\necho "$*" >> "{log_file}"\n')
    agy_script.chmod(agy_script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(bin_dir), prepend=":")
    return log_file


def _setup_workspace(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "plugins"
    source.mkdir()
    return source, tmp_path / "dist"


def _create_plugin(source: Path, name: str, author: object = "gnantel",
                   with_logo: bool = False, with_evals: bool = False) -> Path:
    plugin_dir = source / name
    manifest_dir = plugin_dir / ".claude-plugin"
    manifest_dir.mkdir(parents=True)
    (manifest_dir / "plugin.json").write_text(json.dumps({
        "name": name, "version": "0.1.0", "description": f"{name} description", "author": author,
    }))
    if with_logo:
        (plugin_dir / "assets").mkdir()
        (plugin_dir / "assets" / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>\n")
    if with_evals:
        (plugin_dir / "evals").mkdir()
        (plugin_dir / "evals" / "case.yaml").write_text("name: sample\n")
    return plugin_dir


def _write_agent(
    plugin_dir: Path,
    filename: str,
    model: str,
    body: str = "Review diff.\n",
    tools: str = "[Read, Bash]",
) -> None:
    agents_dir = plugin_dir / "agents"
    agents_dir.mkdir(exist_ok=True)
    (agents_dir / filename).write_text(f"---\nname: {filename[:-3]}\ntools: {tools}\nmodel: {model}\n---\n\n{body}")
