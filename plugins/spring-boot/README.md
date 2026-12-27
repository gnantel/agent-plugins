# spring-boot

Spring Boot conventions for Java services. Enable it per project; its
reviewer joins `/pr-workflow:review-branch` automatically.

## Install

```
/plugin marketplace add gnantel/claude-plugins
/plugin install spring-boot@personal
```

In Antigravity (copies the plugin into `~/.gemini/config/plugins/`, so rerun
after updating; reviewers run as generic subagents under
`/pr-workflow:review-branch`):

```bash
agy plugin install ~/work/claude-plugins/plugins/spring-boot
```

| Path | Purpose |
|---|---|
| `skills/spring-boot/standards/general.md` | The rules (SB1–SB7) |
| `skills/spring-boot/SKILL.md` | Loads the rules before Claude writes Spring code |
| `agents/spring-reviewer.md` | Configuration per package, Settings and YAML defaults, constructor injection, Spring import boundaries, visibility |

The rules assume the `@YamlPropertySource` annotation from my Spring
utilities, which loads a YAML file as a default property source.
