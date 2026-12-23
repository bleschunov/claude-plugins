# claude-plugins

Personal Claude Code plugins, published as a plugin marketplace.

| Plugin | What it does |
| --- | --- |
| [statusline](plugins/statusline) | Status line: model, session cost, and remaining 5h / 7d rate limits |
| [katya](plugins/katya) | Skills for Katya Elizarova: `katya-voice` (her tone of voice, used by the other writing skills), `katya-new-post` (writes a new text from her old Telegram posts, long enough for b17), `b17-article-rules` (checks a text against b17.ru rules), `b17-article-publish`, `b17-forum-reply` and `katya-comment` (b17 articles and LinkedIn posts), `linkedin-outreach-katya`; the last four publish or send without asking |
| [dmitry](plugins/dmitry) | Skills for Dmitry: `linkedin-posts-dmitry`, `linkedin-outreach-dmitry` (sends connection requests without asking) |
| [photo-album](plugins/photo-album) | Picks the best photos from a trip or event and builds an HTML photo book with maps and print-ready cards |
| [youtube-upload](plugins/youtube-upload) | Uploads videos to YouTube with title, description, tags, cover, captions and scheduling; keys stay in the system keyring |
| [memory-film](plugins/memory-film) | Turns personal trip or event footage into a finished memory film: shot selection, edit plan, original music, titles, sound mix, cover |
| [morning-digest](plugins/morning-digest) | Morning audio digest «Утро в Суботице»: fresh news by section, a two-host dialogue voiced locally with Libra TTS, MP3 with music and chapters |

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

## Requirements

- `photo-album`, `youtube-upload`, `memory-film`, `morning-digest`: [uv](https://docs.astral.sh/uv/). The skills are written in Russian.
- `memory-film`: ffmpeg 6+ with `zscale` and `libx264`. Set `FFMPEG_DIR` if the system one does not work.
- `youtube-upload`: your own Google OAuth client.
- `morning-digest`: Apple Silicon (Libra TTS runs on MLX) and ffmpeg.
