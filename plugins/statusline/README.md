# statusline

A Claude Code mod that replaces the status line under the prompt with one compact row:

```
Opus 5.5 | Session: $1.23 | 5h left: 82% | 7d left: 64%
```

It shows the current model, the estimated cost of the session so far, and how much of the
five-hour and seven-day rate-limit windows is still left. The limit figures appear only on a
subscription, once the first response has reported them. No `jq`, scripts or settings are needed:
the figures come straight from the engine. If you had a `statusLine` command in
`~/.claude/settings.json`, you can remove it.
