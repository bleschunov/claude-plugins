# claude-plugins

Personal Claude Code plugins, published as a plugin marketplace.

| Plugin | What it does |
| --- | --- |
| [statusline](plugins/statusline) | Status line: model, session cost, and remaining 5h / 7d rate limits |

## Install

At the prompt of a terminal Claude Code session:

```
/plugin install statusline --marketplace bleschunov/claude-plugins
```

From a shell:

```
claude plugin install statusline --marketplace bleschunov/claude-plugins
```

Answer `y` to add the marketplace, then pick the scope (user scope = every session on this machine).

Update later with `/plugin marketplace update bleschunov-plugins`.
