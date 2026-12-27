# agent-plugins

My personal agent plugin marketplace (`personal`).

| Plugin | What it does | Enable |
|---|---|---|
| [coding-standards](plugins/coding-standards) | Coding style rules and style reviewers | Globally |
| [pr-workflow](plugins/pr-workflow) | Issue-first pull request workflow | Globally |
| [operational-readiness](plugins/operational-readiness) | Operational rules and reviewers for services | Per project (services) |
| [spring-boot](plugins/spring-boot) | Spring Boot conventions and reviewer | Per project (Spring Boot) |

## Install

In Claude Code, from GitHub:

```
/plugin marketplace add gnantel/agent-plugins
/plugin install coding-standards@personal
/plugin install pr-workflow@personal
```

or from the local checkout, which is handier while editing the rules:

```
/plugin marketplace add ~/work/agent-plugins
```

Add the summaries to `~/.claude/CLAUDE.md`:

```
@~/work/agent-plugins/plugins/coding-standards/summary.md
@~/work/agent-plugins/plugins/pr-workflow/summary.md
```

Enable the per-project plugins (only the ones that apply) by adding to its
`.claude/settings.json`:

```json
{
  "enabledPlugins": {
    "operational-readiness@personal": true,
    "spring-boot@personal": true
  }
}
```

and describing that project's tools in `.claude/operational.md` (metrics
library and naming, logging library and required fields, resilience library
and default policies).

In Antigravity, stage the plugins into `dist/` with `just build-antigravity`
(or `python3 antigravity/build.py`) and install the global plugins with
`agy plugin install`:

```bash
just build-antigravity
agy plugin install dist/coding-standards
agy plugin install dist/pr-workflow
```

`just build-antigravity --install` installs every plugin globally, and
`just validate` stages and checks every plugin with
`agy plugin validate --strict`. `agy plugin install` copies each plugin into
`~/.gemini/config/plugins/`, so rebuild and reinstall after updating the
checkout. Each plugin bundles `rules/AGENTS.md`, which Antigravity loads and
unloads with the plugin.

To enable per-project plugins in an Antigravity repository without
installing them globally, stage the plugins inside the repository and list the
ones that apply in `.agents/plugins.json`:

```bash
python3 ~/work/agent-plugins/antigravity/build.py --source ~/work/agent-plugins/plugins --output .agents/agent-plugins
```

```json
{
  "entries": [
    {
      "path": ".agents/agent-plugins",
      "include_only": [
        "operational-readiness",
        "spring-boot"
      ]
    }
  ]
}
```

Antigravity loads `.agents/plugins.json` entries only from inside the
workspace or its repository root (absolute paths, `../`, and symlinks outside
the workspace are skipped).

## How reviews work

`/pr-workflow:review-branch` runs every enabled agent named `*-reviewer`, from
any plugin, in parallel. A review plugin provides:

- agents named `<name>-reviewer`, each checking a narrow set of rule IDs,
  reading its rules from `${CLAUDE_PLUGIN_ROOT}/skills/<plugin>/standards/`
  and returning findings in the shared format, and
- a skill with the same name as the plugin, holding those rules in
  `standards/` and loading them before Claude writes code.

Adding a review plugin that follows this shape extends `/review-branch` with no
other changes. When Claude creates a PR, the pr-workflow hook blocks
it until the current commit has passed `/review-branch`.

In Antigravity, child sessions use the built-in `conversations` skill with
native worktrees or worktrees created via `git worktree add` when starting
on the main checkout. Plugin reviewers are not registered as agent types,
so `/review-branch` runs each `agents/<name>-reviewer.md` file in parallel
in a generic subagent.

## Changing rules

Edit the plugin's `standards/` files, bump its `version` in
`.claude-plugin/plugin.json`, then run `/plugin marketplace update personal`.
Rules that reviews keep flagging should become lint or ast-grep checks in the
project template instead.
In Antigravity, rerun `just build-antigravity` and reinstall the updated
plugin from `dist/` (or re-stage it in projects using `.agents/plugins.json`).

## Tests and evals

- **Unit tests** cover the deterministic code (the PR-review hook and the
  Copilot review loop's scripts): `just test`. They're fast and free, so run
  them on every change.
- **Evals** check that the skills and reviewers behave as intended, with
  and without the plugin: `just eval <plugin>` (for example
  `just eval coding-standards`). Each case in a plugin's `evals/` folder
  builds a scratch repository with a planted violation of one rule, next to
  a look-alike the rules allow, and graders check the review. Run them when
  a skill or reviewer changes. Each case makes an agent run with and
  without the plugin (one run per case), plus Sonnet grading of each answer. Every run prints its cost, and `--max-cost-usd`
  sets a ceiling.

The evals grant `git`, `gh`, `python3` and `Edit` to every case, the tools
the cases declare in `allowed_tools` that the eval runner gates. Keep the
recipe in the `justfile` and the cases' `allowed_tools` in step: a tool a
case declares but the recipe doesn't grant fails that case with `not
granted`. The grants apply to every case in the run, and Bash commands and
file writes still run inside the eval sandbox, which on
Ubuntu needs `bubblewrap` and `socat` installed and an AppArmor profile for
`bwrap` (see [sandboxing](https://code.claude.com/docs/en/sandboxing)).
Results are written to each plugin's `evals/results/`, which git ignores.
