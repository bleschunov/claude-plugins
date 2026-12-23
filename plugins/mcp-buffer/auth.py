# /// script
# requires-python = ">=3.10"
# dependencies = ["keyring"]
# ///
"""Ключ Buffer для MCP-сервера. Один на Claude Code и bb, лежит в системном keyring (на Маке — Связка ключей).

    login     спросит ключ и сохранит, ввод не виден
    status    есть ли ключ
    logout    стереть ключ с этого компьютера
    headers   заголовок для Claude Code и bb, содержит ключ
"""

import getpass
import json
import sys

import keyring

SERVICE = "buffer-mcp"
ENTRY = "api_key"
HELP = "https://github.com/bleschunov/claude-plugins#mcp-servers"


def main():
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    key = keyring.get_password(SERVICE, ENTRY)
    if command == "login":
        key = getpass.getpass("Ключ Buffer (publish.buffer.com → Settings → API): ").strip()
        if not key:
            sys.exit("Пустой ключ не сохранён")
        keyring.set_password(SERVICE, ENTRY, key)
        print("Ключ сохранён")
    elif command == "headers":
        if not key:
            sys.exit(f"Ключа Buffer нет. Как добавить: {HELP}")
        print(json.dumps({"Authorization": f"Bearer {key}"}))
    elif command == "status":
        print("Ключ есть" if key else "Ключа нет")
    elif command == "logout":
        if key:
            keyring.delete_password(SERVICE, ENTRY)
        print("Ключа больше нет. Отозвать его можно в настройках Buffer")
    else:
        sys.exit(__doc__)


main()
