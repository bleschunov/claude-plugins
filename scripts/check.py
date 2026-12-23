"""Проверяет, что каждый плагин ставится и в Claude Code, и в bb: python3 scripts/check.py"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_ONLY = {"statusline"}  # меняет интерфейс самого Claude Code
COPIES = [  # bb не берёт файлы вне папки плагина, поэтому общий код лежит копиями
    ["mcp-buffer/mcp_proxy.ts", "mcp-google-drive/mcp_proxy.ts", "mcp-google-sheets/mcp_proxy.ts"],
    ["mcp-google-drive/auth.py", "mcp-google-sheets/auth.py"],
]


def read(path):
    return json.loads((ROOT / path).read_text())


errors = []
plugins = {p.name for p in (ROOT / "plugins").iterdir() if p.is_dir()}
for path, key, expected in ((".claude-plugin/marketplace.json", "name", plugins),
                            (".bb/plugins.json", "name", plugins - CLAUDE_ONLY),
                            ("marketplace.json", "id", plugins - CLAUDE_ONLY)):
    listed = {p[key] for p in read(path)["plugins"]}
    errors += [f"{path}: нет {n}" for n in sorted(expected - listed)]
    errors += [f"{path}: лишний {n}" for n in sorted(listed - expected)]

for name in sorted(plugins - CLAUDE_ONLY):
    files = [f"plugins/{name}/{f}" for f in (".claude-plugin/plugin.json", "package.json", "server.ts", "icon.svg")]
    missing = [f"нет {f}" for f in files if not (ROOT / f).is_file()]
    errors += missing
    if missing:
        continue
    claude, bb = read(files[0]), read(files[1])
    if claude["version"] != bb["version"]:
        errors.append(f"{name}: версии расходятся, {claude['version']} и {bb['version']}")
    if bb["name"] != f"bb-plugin-{name}":
        errors.append(f"{name}: в package.json имя должно быть bb-plugin-{name}")
    if (ROOT / "plugins" / name / "skills").is_dir() and not bb["bb"].get("skills"):
        errors.append(f"{name}: в package.json не указаны skills")

for group in COPIES:
    if len({(ROOT / "plugins" / f).read_bytes() for f in group}) > 1:
        errors.append("копии расходятся: " + ", ".join(group))

sys.exit("\n".join(errors) if errors else print("Всё на месте"))
