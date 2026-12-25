# claude-plugins

Личный маркетплейс плагинов и MCP-серверов. Репозиторий публичный: не клади сюда ключи, ссылки на личные таблицы, ID каналов и имена людей из баз.

## Главное требование

Всё новое в этом репозитории должно ставиться и в Claude Code, и в [bb](https://github.com/get-bb/bb). То же при изменении существующего: не ломай установку ни там, ни там. Исключение только для того, что в bb не имеет смысла, как `statusline`; его впиши в `CLAUDE_ONLY` в `scripts/check.py` и в README.

## Новый плагин

Папка `plugins/<имя>/`:

| Файл | Для чего |
| --- | --- |
| `.claude-plugin/plugin.json` | манифест Claude Code |
| `package.json` | манифест bb: имя `bb-plugin-<имя>`, блок `bb` с `server`, `branding.icon` и, если есть скиллы, `skills` |
| `server.ts` | обязателен для bb; если делать нечего, пустая функция, как в `memories` |
| `icon.svg` | иконка для bb |
| `skills/<скилл>/SKILL.md` | скиллы, общие для обоих |

Плагин впиши в три каталога: `.claude-plugin/marketplace.json` (Claude Code), `.bb/plugins.json` и корневой `marketplace.json` (bb), а также в таблицу и команды установки в `README.md`.

- Версия стоит в `plugin.json` и в `package.json`. Поднимай обе при каждом изменении плагина.
- `description` в `SKILL.md` бери в двойные кавычки: при ошибке в YAML bb молча пропускает скилл.
- `${CLAUDE_SKILL_DIR}` и префикс `плагин:скилл` в bb могут не работать. Пиши в скилле, что делать без них.
- bb не берёт код вне папки плагина, в том числе по симлинкам. Общий код держи копиями и впиши их в `COPIES` в `scripts/check.py`.

## Новый MCP-сервер

Отдельный плагин `mcp-<сервис>`, образец — `mcp-buffer`:

- `.mcp.json` подключает сервер в Claude Code, `headersHelper` берёт заголовок из `auth.py headers`;
- `server.ts` подключает его в bb через `mcp_proxy.ts`, который зовёт тот же `auth.py`;
- `auth.py` умеет `login`, `status`, `logout`, `headers`. Ключи и токены в системном keyring, один вход на Claude Code и bb. Для серверов без keyring можно читать вход из файла, как в `mcp-google-sheets`; переменные с секретами Claude Code плагинам не передаёт. Вход должен жить как можно дольше: бери refresh-токен, а у ключа — самый долгий срок. Сроки пиши в README.

## Проверка

```
python3 scripts/check.py
claude plugin validate plugins/<имя>
```

Потом поставь плагин в Claude Code и в bb и убедись, что он запустился. В bb проверь обе установки, они ведут себя по-разному: из папки (`bb plugin install path:<репозиторий> --plugin <имя>`) и из запушенной ветки (`bb plugin install git:https://github.com/bleschunov/claude-plugins.git@<ветка> --plugin <имя>`). При установке из git сервер собирается в `dist/`, поэтому пути от `import.meta.url` там другие.
