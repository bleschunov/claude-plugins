# claude-plugins

Personal Claude Code plugins, published as a plugin marketplace.

| Plugin | What it does |
| --- | --- |
| [statusline](plugins/statusline) | Status line: model, session cost, and remaining 5h / 7d rate limits |
| [smm](plugins/smm) | Katya's and Dmitry's social media. `/smm:smm` goes through everything in one run and keeps a journal. Katya: `katya-voice` (her tone of voice), `katya-new-post` (new text from her old Telegram posts), `linkedin-post-katya`, `katya-comment` (b17 and LinkedIn), `linkedin-outreach-katya`, `b17-article-rules`, `b17-article-publish`, `b17-forum-reply`. Dmitry: `linkedin-posts-dmitry`, `linkedin-comment-dmitry`, `linkedin-outreach-dmitry`. Everything that posts, comments or sends does it without asking |
| [memories](plugins/memories) | `memory-film`: turns personal trip or event footage into a finished film (shot selection, edit plan, original music, titles, sound mix, cover). `photo-album`: picks the best photos and builds an HTML photo book with maps and print-ready cards |
| [youtube-upload](plugins/youtube-upload) | Uploads videos to YouTube with title, description, tags, cover, captions and scheduling; keys stay in the system keyring |
| [morning-digest](plugins/morning-digest) | Morning audio digest «Утро в Суботице»: fresh news by section, a two-host dialogue voiced locally with Libra TTS, MP3 with music and chapters |
| [katya-video](plugins/katya-video) | Katya's YouTube videos before the shoot. `katya-video-script`: script in her spoken voice, with timing and fact checks. `katya-script-review`: producer's edit. `katya-shoot-pack`: teleprompter, printout, title, description and Telegram announcement. Publishes nothing |

## Install

At the prompt of a terminal Claude Code session:

```
/plugin install statusline --marketplace bleschunov/claude-plugins
```

From a shell:

```
claude plugin install statusline --marketplace bleschunov/claude-plugins
```

Same for the other plugins in the table. Answer `y` to add the marketplace, then pick the scope (user scope = every session on this machine).

Update later with `/plugin marketplace update bleschunov-plugins`.

### Install in bb

[bb](https://github.com/get-bb/bb) can install everything except `statusline`, which only changes Claude Code's own status line:

```
bb marketplace add git:https://github.com/bleschunov/claude-plugins.git@master
bb plugin install smm@bleschunov-plugins
bb plugin install memories@bleschunov-plugins
bb plugin install morning-digest@bleschunov-plugins
bb plugin install youtube-upload@bleschunov-plugins
bb plugin install katya-video@bleschunov-plugins
```

Update with `bb plugin update --all`.

- `smm` works through Claude in Chrome, which bb keeps off. Turn it on: `bb plugin config provider-claude-code set chromeEnabled true`.
- bb also lists the skills of plugins installed in Claude Code. Install a plugin in one of the two places, otherwise its skills show up twice.
- Each plugin keeps its version in two files, `.claude-plugin/plugin.json` and `package.json`. Change both.

### Moving from the old plugins

`katya` and `dmitry` are now part of `smm`; `memory-film` and `photo-album` are part of `memories`. Update the marketplace and install the new ones, the old ones go away by themselves:

```
claude plugin marketplace update bleschunov-plugins
claude plugin install smm@bleschunov-plugins
claude plugin install memories@bleschunov-plugins
```

## Requirements

- `memories`, `youtube-upload`, `morning-digest`: [uv](https://docs.astral.sh/uv/). The skills are written in Russian.
- `memories`: `memory-film` needs ffmpeg 6+ with `zscale` and `libx264`. Set `FFMPEG_DIR` if the system one does not work.
- `youtube-upload`: your own Google OAuth client.
- `morning-digest`: Apple Silicon (Libra TTS runs on MLX) and ffmpeg.
- `katya-video`: Python 3. Install `smm` too: the voice comes from its `katya-voice`. The skills are written in Russian.
- `smm`: the Claude in Chrome extension in both Chrome profiles, and the Google Drive, Google Sheets and Buffer connectors.

### Running `smm` without permission prompts

The skills do not ask for approval, but Claude Code itself still asks before it uses a tool. To allow the tools for good, add rules to `~/.claude/settings.json`. Check the server names in `/mcp` first, they depend on how a connector was added:

```json
{
  "permissions": {
    "allow": [
      "mcp__claude-in-chrome__*",
      "mcp__claude_ai_Buffer__get_account",
      "mcp__claude_ai_Buffer__list_channels",
      "mcp__claude_ai_Buffer__list_posts",
      "mcp__claude_ai_Buffer__get_post",
      "mcp__claude_ai_Buffer__create_post",
      "mcp__claude_ai_Google_Drive__search_files",
      "mcp__claude_ai_Google_Sheets__get_spreadsheet",
      "mcp__claude_ai_Google_Sheets__get_values",
      "mcp__claude_ai_Google_Sheets__append_values",
      "mcp__claude_ai_Google_Sheets__update_values",
      "mcp__claude_ai_Google_Sheets__update_formulas"
    ]
  }
}
```

These rules apply to every session, not only to `smm`.
