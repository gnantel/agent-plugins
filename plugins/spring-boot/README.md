# spring-boot

Spring Boot conventions for Java services. Enable it per project; its
reviewer joins `/pr-workflow:review-branch` automatically.

## Install

```
/plugin marketplace add gnantel/agent-plugins
/plugin install spring-boot@personal
```

In Antigravity, stage the plugins into the project and enable `spring-boot` in
`.agents/plugins.json`:

```bash
python3 ~/work/agent-plugins/antigravity/build.py --source ~/work/agent-plugins/plugins --output .agents/agent-plugins
```

```json
{
  "entries": [
    {
      "path": ".agents/agent-plugins",
      "include_only": ["spring-boot"]
    }
  ]
}
```

| Path | Purpose |
|---|---|
| `rules/AGENTS.md` | Triggers the `spring-boot` skill when the plugin is enabled in Antigravity |
| `skills/spring-boot/standards/general.md` | The rules (SB1–SB7) |
| `skills/spring-boot/SKILL.md` | Loads the rules before Claude writes Spring code |
| `agents/spring-reviewer.md` | Configuration per package, Settings and YAML defaults, constructor injection, Spring import boundaries, visibility |

The rules assume the `@YamlPropertySource` annotation from my Spring
utilities, which loads a YAML file as a default property source.
