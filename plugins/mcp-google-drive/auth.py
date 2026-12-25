# /// script
# requires-python = ">=3.10"
# dependencies = ["keyring"]
# ///
"""Вход в Google для MCP-серверов Drive и Sheets. Один вход на оба сервера, в Claude Code и в bb.

OAuth-клиент и токен лежат в системном keyring (на Маке — Связка ключей), служба «google-mcp».
На сервере, где keyring нет, вход берётся из файла ~/.config/google-mcp/login.json. Есть файл — keyring не нужен.
Переменные окружения не подходят: Claude Code не передаёт плагинам те, что похожи на секреты.

    login [client_secret.json]   войти; файл нужен только в первый раз
    status                       действует ли вход и какие права выданы
    logout                       отозвать доступ и стереть токен
    headers                      заголовок для Claude Code и bb, содержит токен
    export                       содержимое login.json для сервера, только через | или в файл
"""

import base64
import hashlib
import json
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import keyring

SERVICE = "google-mcp"
HELP = "https://github.com/bleschunov/claude-plugins#mcp-servers"
PORT = 8765
REDIRECT = f"http://localhost:{PORT}/callback"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SCOPES = [f"https://www.googleapis.com/auth/{s}" for s in ("drive.readonly", "drive.file", "spreadsheets")]
FILE = Path.home() / ".config/google-mcp/login.json"


def load(name):
    raw = keyring.get_password(SERVICE, name)
    return json.loads(raw) if raw else None


def post(url, fields):
    request = urllib.request.Request(url, urllib.parse.urlencode(fields).encode())
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            error = json.loads(e.read()).get("error", e.code)
        except ValueError:
            error = e.code
        sys.exit(f"Google отказал: {error}. Как войти заново: {HELP}")
    except OSError as e:
        sys.exit(f"Нет связи с Google: {e}")


def saved_login():
    keys = ("client_id", "client_secret", "refresh_token")
    if FILE.exists():
        try:
            data = json.loads(FILE.read_text())
            return {key: data[key] for key in keys}
        except (OSError, ValueError, KeyError, TypeError):
            sys.exit(f"{FILE}: не читается или нет полей {', '.join(keys)}. Как сделать файл: {HELP}")
    client, token = load("client"), load("token")
    if not client or not token:
        sys.exit(f"Входа в Google нет. Как войти: {HELP}")
    return {**client, "refresh_token": token["refresh_token"]}


def refresh():
    return post(TOKEN_URL, {**saved_login(), "grant_type": "refresh_token"})


def export():
    if sys.stdout.isatty():
        sys.exit("Здесь ключи, на экран их не вывожу. Передай через | или запиши в файл")
    print(json.dumps(saved_login()))


def wait_for_code(url, state):
    answer = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            query = dict(urllib.parse.parse_qsl(parsed.query))
            ours = parsed.path == "/callback" and secrets.compare_digest(query.get("state", ""), state)
            if ours:
                answer.update(query)
            self.send_response(200 if ours else 404)
            self.send_header("content-type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Готово, вкладку можно закрыть.".encode() if ours else b"")

        def log_message(self, *args):
            pass

    with HTTPServer(("localhost", PORT), Handler) as server:
        print(f"Открываю браузер. Если не открылся, перейди сам:\n{url}", flush=True)
        webbrowser.open(url)
        while not answer:
            server.handle_request()
    if "code" not in answer:
        sys.exit(f"Вход не выполнен: {answer.get('error')}")
    return answer["code"]


def login(path=None):
    if path:
        data = json.loads(Path(path).expanduser().read_text())
        info = data.get("web") or data.get("installed")
        if not info:
            sys.exit(f"{path}: не похоже на OAuth-клиент Google")
        client = {"client_id": info["client_id"], "client_secret": info["client_secret"]}
    else:
        client = load("client")
        if not client:
            sys.exit("Укажи файл OAuth-клиента: login <client_secret.json>")
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    code = wait_for_code(AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client["client_id"], "redirect_uri": REDIRECT, "response_type": "code",
        "scope": " ".join(SCOPES), "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "access_type": "offline", "prompt": "consent"}), state)
    token = post(TOKEN_URL, {**client, "code": code, "code_verifier": verifier, "redirect_uri": REDIRECT,
                             "grant_type": "authorization_code"})
    if "refresh_token" not in token:
        sys.exit("Google не выдал постоянный токен. Повтори вход")
    keyring.set_password(SERVICE, "client", json.dumps(client))
    keyring.set_password(SERVICE, "token", json.dumps({k: token[k] for k in ("refresh_token", "scope") if k in token}))
    missing = set(SCOPES) - set(token.get("scope", "").split())
    if path:
        print("OAuth-клиент сохранён в keyring, скачанный файл можно удалить")
    print("Вход выполнен." + (f" Не выданы права: {', '.join(sorted(missing))}. Повтори вход и отметь все галочки"
                              if missing else ""))


def main():
    command, *rest = sys.argv[1:] or [""]
    if command in ("login", "logout") and FILE.exists():
        sys.exit(f"Вход взят из файла {FILE}. Сначала удали его")
    if command == "login" and len(rest) <= 1:
        login(*rest)
    elif command == "headers":
        print(json.dumps({"Authorization": f"Bearer {refresh()['access_token']}"}))
    elif command == "status":
        print("Вход действует. Права: " + refresh().get("scope", "неизвестны"))
    elif command == "export":
        export()
    elif command == "logout":
        token = load("token")
        if token:
            keyring.delete_password(SERVICE, "token")
            post(REVOKE_URL, {"token": token["refresh_token"]})
        print("Токена больше нет")
    else:
        sys.exit(__doc__)


main()
