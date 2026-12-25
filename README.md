# claude-plugins

Personal plugins and MCP servers for Claude Code and [bb](https://github.com/get-bb/bb), published as a plugin marketplace.

| Plugin | What it does |
| --- | --- |
| [statusline](plugins/statusline) | Status line: model, session cost, and remaining 5h / 7d rate limits |
| [smm](plugins/smm) | Katya's and Dmitry's social media. `/smm:smm` goes through everything in one run and keeps a journal. Katya: `katya-voice` (her tone of voice), `katya-new-post` (new text from her old Telegram posts), `linkedin-post-katya`, `katya-comment` (b17 and LinkedIn), `linkedin-outreach-katya`, `b17-article-rules`, `b17-article-publish`, `b17-forum-reply`. Dmitry: `linkedin-posts-dmitry`, `linkedin-comment-dmitry`, `linkedin-outreach-dmitry`. Everything that posts, comments or sends does it without asking |
| [katya-forms](plugins/katya-forms) | Fills in Katya's application forms, vacancy replies and profiles from her published facts, asks for the rest in one list, submits only after a yes |
| [katya-media-comment](plugins/katya-media-comment) | Katya's comments for journalists: a ready text or short lines for a call, with facts checked, and a reply to the editor |
| [katya-print-sheets](plugins/katya-print-sheets) | Print-ready PDF sheets from pictures: F-44 labels, an A4 grid, one photo per A4, an A6 postcard |
| [katya-mail-triage](plugins/katya-mail-triage) | `katya-mail-triage`: triages Katya's Gmail for the previous day, on a Monday for Friday to Sunday, into a summary and actions in order of priority, emailed to the same mailbox on request. `katya-support`: a warm note to Katya based on the facts of her day, with no mention of work on weekends |
| [laundry-notebook](plugins/laundry-notebook) | Transfers handwritten laundry notebook pages into a Google Sheet: applies the answers to open questions, reads the photo, records the orders, checks the sums and updates the question list. Writes without asking |
| [memories](plugins/memories) | `memory-film`: turns personal trip or event footage into a finished film (shot selection, edit plan, original music, titles, sound mix, cover). `photo-album`: picks the best photos and builds an HTML photo book with maps and print-ready cards |
| [youtube-upload](plugins/youtube-upload) | Uploads videos to YouTube with title, description, tags, cover, captions and scheduling; keys stay in the system keyring |
| [morning-digest](plugins/morning-digest) | Morning audio digest «Утро в Суботице»: fresh news by section, a two-host dialogue voiced locally with Libra TTS, MP3 with music and chapters |
| [mcp-buffer](plugins/mcp-buffer) | [Buffer's MCP server](https://buffer.com/mcp): publish and schedule social media posts |
| [mcp-google-drive](plugins/mcp-google-drive) | [Google's Drive MCP server](https://developers.google.com/workspace/guides/configure-mcp-servers): search, read and create files |
| [mcp-google-sheets](plugins/mcp-google-sheets) | Google's Sheets MCP server: read and edit spreadsheets |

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
bb plugin install katya-forms@bleschunov-plugins
bb plugin install katya-media-comment@bleschunov-plugins
bb plugin install katya-print-sheets@bleschunov-plugins
bb plugin install katya-mail-triage@bleschunov-plugins
bb plugin install laundry-notebook@bleschunov-plugins
bb plugin install memories@bleschunov-plugins
bb plugin install morning-digest@bleschunov-plugins
bb plugin install youtube-upload@bleschunov-plugins
bb plugin install mcp-buffer@bleschunov-plugins
bb plugin install mcp-google-drive@bleschunov-plugins
bb plugin install mcp-google-sheets@bleschunov-plugins
```

Update with `bb plugin update --all`.

- `smm` works through Claude in Chrome, which bb keeps off. Turn it on: `bb plugin config provider-claude-code set chromeEnabled true`.
- bb also lists the skills of plugins installed in Claude Code. Install a plugin in one of the two places, otherwise its skills show up twice.

### Moving from the old plugins

`katya` and `dmitry` are now part of `smm`; `memory-film` and `photo-album` are part of `memories`. Update the marketplace and install the new ones, the old ones go away by themselves:

```
claude plugin marketplace update bleschunov-plugins
claude plugin install smm@bleschunov-plugins
claude plugin install memories@bleschunov-plugins
```

## MCP servers

`smm` needs all three. Each is a plugin of its own, so install only the ones you want. In Claude Code you can skip them if you already use the claude.ai connectors for the same services: a plugin with the same address hides the connector.

Keys and tokens are kept in the system keyring (Keychain on a Mac). Sign in once per computer, in a terminal: the sign-in is shared by Claude Code and bb. For bb, do it on the computer where the bb server runs. All three need [uv](https://docs.astral.sh/uv/).

### Buffer

1. Create a key in Buffer: Settings → API → New Key. Set its expiry to 1 year, the longest Buffer offers; the default is 30 days. Only the organization owner can create keys.
2. Save it, the command asks for the key:

```
uv run https://raw.githubusercontent.com/bleschunov/claude-plugins/master/plugins/mcp-buffer/auth.py login
```

When the key expires, do the same again.

### Google Drive and Google Sheets

One sign-in covers both.

1. Open Google's [quick setup](https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp&clientType=web&isAgent=true). It turns on the APIs and creates an OAuth client marked "Use this client for an AI-powered agent"; Google refuses clients without that mark, so the client of `youtube-upload` does not fit.
2. Add the redirect URI `http://localhost:8765/callback` to the client and download its JSON.
3. In [Audience](https://console.cloud.google.com/auth/audience), check the publishing status. If it says Testing, press Publish app, otherwise Google ends the sign-in after 7 days.
4. Sign in and tick every permission:

```
uv run https://raw.githubusercontent.com/bleschunov/claude-plugins/master/plugins/mcp-google-drive/auth.py login ~/Downloads/client_secret_XXX.json
```

The access token renews itself. The sign-in lasts until you revoke it or leave it unused for 6 months. To sign in again, run the same command without the file.

Instead of `login`, both scripts also take `status` and `logout`.

#### On a server without a keyring

Put the sign-in into `~/.config/google-mcp/login.json`. If the file is there, the plugins use it and leave the keyring alone; without it nothing changes. Environment variables do not work: Claude Code does not pass the ones that look like secrets to plugins.

`export` prints the content of the file from the sign-in saved on your computer, only into a pipe or a file:

```
uv run https://raw.githubusercontent.com/bleschunov/claude-plugins/master/plugins/mcp-google-drive/auth.py export | ssh <server> 'umask 077; mkdir -p ~/.config/google-mcp; cat > ~/.config/google-mcp/login.json'
```

The file gives access to your Google Drive, so keep it out of repositories and images. It is the same sign-in: `logout` on your computer cuts off the server too.

## Requirements

- `katya-print-sheets`, `katya-mail-triage`: [uv](https://docs.astral.sh/uv/). `katya-mail-triage` also needs a Gmail connector signed in to Katya's mailbox; Google Calendar is optional: it finds double bookings and gives `katya-support` facts about the day. Buffer is optional too, for published posts.
- `laundry-notebook`: Google Drive and Google Sheets, either the claude.ai connectors or the [MCP servers](#mcp-servers) from here, signed in to an account that can edit the sheet. The skill is written in Russian.
- `memories`, `youtube-upload`, `morning-digest`: [uv](https://docs.astral.sh/uv/). The skills are written in Russian.
- `memories`: `memory-film` needs ffmpeg 6+ with `zscale` and `libx264`. Set `FFMPEG_DIR` if the system one does not work.
- `youtube-upload`: your own Google OAuth client.
- `morning-digest`: Apple Silicon (Libra TTS runs on MLX) and ffmpeg.
- `smm`: the Claude in Chrome extension in both Chrome profiles, and Google Drive, Google Sheets and Buffer: either the claude.ai connectors or the [MCP servers](#mcp-servers) from here.

### Running `smm` without permission prompts

The skills do not ask for approval, but Claude Code itself still asks before it uses a tool. To allow the tools for good, add rules to `~/.claude/settings.json`. Check the server names in `/mcp` first, they depend on how a connector was added. For the plugins from here the prefixes are `mcp__plugin_mcp-buffer_buffer__`, `mcp__plugin_mcp-google-drive_google-drive__` and `mcp__plugin_mcp-google-sheets_google-sheets__`:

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
