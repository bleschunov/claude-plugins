# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-api-python-client",
#     "google-auth-oauthlib",
#     "keyring",
# ]
# ///
"""Загрузка видео на YouTube с диска.

Ключ OAuth и токен лежат в системном keyring (на Маке — Связка ключей), служба «youtube-upload»:
записи client_secret, channels (список каналов) и token:<id канала>. Файлов с секретами рядом со скриптом нет.

    uv run youtube_upload.py auth status                 # что есть в keyring и какие каналы подключены
    uv run youtube_upload.py auth login                  # подключить ещё канал / войти заново (откроется браузер)
    uv run youtube_upload.py auth import --client-secret client_secret.json [--token token.json]
    uv run youtube_upload.py upload video.mp4 --title "Название" [--channel "Канал"] [--dry-run]

Метаданные можно положить рядом с видео файлом video.json:
    {"title": "...", "description": "...", "tags": ["..."], "channel": "...",
     "privacy": "private", "publish_at": "2026-12-05T10:00:00Z"}
Параметры командной строки важнее JSON.

После загрузки пишется отметка с id ролика (video.mp4.uploaded.json рядом с файлом),
чтобы не загрузить одно и то же дважды.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import keyring
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
# субтитры, плейлисты и чтение канала требуют расширенного доступа
SCOPES_FULL = SCOPES + ["https://www.googleapis.com/auth/youtube.force-ssl"]
KEYRING_SERVICE = "youtube-upload"
CHUNK = 16 * 1024 * 1024


# ---------- YouTube ----------

def load_secret(name):
    raw = keyring.get_password(KEYRING_SERVICE, name)
    return json.loads(raw) if raw else None


def save_secret(name, text):
    keyring.set_password(KEYRING_SERVICE, name, text)


def token_name(channel_id):
    return f"token:{channel_id}"


def refresh(creds):
    try:
        creds.refresh(Request())
    except RefreshError as e:
        sys.exit(f"Токен YouTube больше не действует ({e}). Войти заново: auth login")


def add_channel(creds):
    """Узнаёт, от какого канала токен, и сохраняет его, не трогая токены других каналов."""
    if not set(SCOPES_FULL) <= set(creds.scopes or []):
        sys.exit("У токена не хватает прав. Войти заново: auth login")
    if not creds.valid:
        refresh(creds)
    items = build("youtube", "v3", credentials=creds).channels().list(
        part="snippet", mine=True).execute().get("items", [])
    if not items:
        sys.exit("У этого аккаунта нет канала на YouTube, вход не сохранён")
    channel_id, title = items[0]["id"], items[0]["snippet"]["title"]
    channels = load_secret("channels") or {}
    save_secret(token_name(channel_id), creds.to_json())
    channels[channel_id] = title
    save_secret("channels", json.dumps(channels, ensure_ascii=False))
    return channel_id, title


def load_channels():
    """Подключённые каналы: {id: название}. Токен старых версий (запись token) переносит в новый вид."""
    channels = load_secret("channels")
    if channels is None:
        old = load_secret("token")
        if not old:
            return {}
        # запись token не удаляем: ею могут пользоваться старые копии скрипта
        add_channel(Credentials.from_authorized_user_info(old, old.get("scopes")))
        channels = load_secret("channels")
    return channels


def pick_channel(wanted=None):
    """Канал по id или части названия. Без указания годится, только если подключён один."""
    channels = load_channels()
    if not channels:
        sys.exit("Нет подключённых каналов. Войти: auth login")
    listing = "\n".join(f"  {title} | {cid}" for cid, title in channels.items())
    if not wanted:
        if len(channels) > 1:
            sys.exit(f"Подключено несколько каналов, укажи нужный через --channel:\n{listing}")
        return next(iter(channels.items()))
    if wanted in channels:
        return wanted, channels[wanted]
    exact = [c for c in channels.items() if c[1].casefold() == wanted.casefold()]
    found = exact or [c for c in channels.items() if wanted.casefold() in c[1].casefold()]
    if len(found) != 1:
        sys.exit(f"{'Под' if found else 'Ни один канал не подходит под'} «{wanted}»"
                 f"{' подходит несколько каналов' if found else ''}. Подключены:\n{listing}")
    return found[0]


def login():
    config = load_secret("client_secret")
    if not config:
        sys.exit("В keyring нет OAuth-клиента. Скачай его (тип Desktop app) из Google Cloud Console и выполни: "
                 "auth import --client-secret <файл>")
    load_channels()  # сначала перенести старый токен, чтобы его канал остался в списке
    # select_account — дать выбрать другой аккаунт, consent — всегда получить refresh-токен
    creds = InstalledAppFlow.from_client_config(config, SCOPES_FULL).run_local_server(
        port=0, prompt="select_account consent")
    channel_id, title = add_channel(creds)
    print(f"вход выполнен: {title} | {channel_id}")


def youtube_client(channel_id):
    info = load_secret(token_name(channel_id))
    if not info:
        sys.exit(f"Нет токена канала {channel_id}. Войти: auth login")
    creds = Credentials.from_authorized_user_info(info, info.get("scopes"))
    if not creds.valid:
        refresh(creds)
        save_secret(token_name(channel_id), creds.to_json())
    return build("youtube", "v3", credentials=creds)


def auth(args):
    if args.action == "import":
        if not (args.client_secret or args.token):
            sys.exit("Укажи --client-secret и/или --token")
        if args.client_secret:
            data = json.loads(Path(args.client_secret).expanduser().read_text())
            if "installed" not in data:
                sys.exit(f"{args.client_secret}: не похоже на client_secret")
            save_secret("client_secret", json.dumps(data))
            print("client_secret: записан в keyring")
        if args.token:
            data = json.loads(Path(args.token).expanduser().read_text())
            if "refresh_token" not in data:
                sys.exit(f"{args.token}: не похоже на token")
            load_channels()
            channel_id, title = add_channel(Credentials.from_authorized_user_info(data, data.get("scopes")))
            print(f"токен записан в keyring: {title} | {channel_id}")
        return
    if args.action == "login":
        login()
    print(f"client_secret: {'есть' if load_secret('client_secret') else 'НЕТ'}")
    channels = load_channels()
    if not channels:
        print("каналы: НЕТ")
    for channel_id, title in channels.items():
        try:
            items = youtube_client(channel_id).channels().list(
                part="snippet,status", mine=True).execute().get("items", [])
        except SystemExit as e:  # недействующий токен одного канала не мешает показать остальные
            print(f"канал: {title} | {channel_id} | {e}")
            continue
        for c in items:
            print(f"канал: {c['snippet']['title']} | {c['id']} | видео длиннее 15 минут: "
                  f"{c['status'].get('longUploadsStatus')}")
        if not items:
            print(f"канал: {title} | {channel_id} | больше не найден")


def upload_to_youtube(yt, path, meta):
    status = {
        "privacyStatus": meta.get("privacy", "private"),
        "selfDeclaredMadeForKids": bool(meta.get("made_for_kids", False)),
    }
    if meta.get("publish_at"):
        # отложенная публикация работает только для private
        status["privacyStatus"] = "private"
        status["publishAt"] = meta["publish_at"]

    for key, api in (("license", "license"), ("embeddable", "embeddable"),
                     ("public_stats_viewable", "publicStatsViewable"),
                     ("contains_synthetic_media", "containsSyntheticMedia")):
        if key in meta:
            status[api] = meta[key]

    snippet = {
        "title": meta["title"][:100],
        "description": meta.get("description", "")[:5000],
        "tags": meta.get("tags", []),
        "categoryId": str(meta.get("category_id", "22")),  # 22 = People & Blogs, 27 = Education
        "defaultLanguage": meta.get("language", "ru"),
    }
    if meta.get("audio_language"):
        snippet["defaultAudioLanguage"] = meta["audio_language"]
    body = {"snippet": snippet, "status": status}
    parts = ["snippet", "status"]
    if meta.get("recording_date"):
        body["recordingDetails"] = {"recordingDate": meta["recording_date"]}
        parts.append("recordingDetails")
    if meta.get("localizations"):
        body["localizations"] = meta["localizations"]
        parts.append("localizations")

    media = MediaFileUpload(str(path), chunksize=CHUNK, resumable=True)
    request = yt.videos().insert(part=",".join(parts), body=body, media_body=media)

    response = None
    retries = 0
    while response is None:
        try:
            st, response = request.next_chunk()
            if st:
                print(f"\r  диск → YouTube: {st.progress():6.1%}", end="", flush=True)
            retries = 0
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and retries < 5:
                retries += 1
                print(f"\n  ошибка {e.resp.status}, повтор {retries}/5")
                continue
            raise
        except (OSError, ConnectionError) as e:  # обрыв сети: продолжаем ту же resumable-загрузку
            if retries < 10:
                retries += 1
                print(f"\n  сбой сети ({e}), повтор {retries}/10 через {5 * retries} с", flush=True)
                time.sleep(5 * retries)
                continue
            raise
    print("\r  диск → YouTube: 100.0%")

    if meta.get("thumbnail"):
        try:
            yt.thumbnails().set(videoId=response["id"], media_body=MediaFileUpload(meta["thumbnail"])).execute()
            print("  обложка установлена")
        except HttpError as e:
            print(f"  обложку поставить не удалось (нужен подтверждённый по телефону канал?): {e}")

    cap = meta.get("captions")
    if cap:
        try:
            yt.captions().insert(
                part="snippet",
                body={"snippet": {"videoId": response["id"], "language": cap.get("language", "ru"),
                                  "name": cap.get("name", ""), "isDraft": False}},
                media_body=MediaFileUpload(cap["file"], mimetype="application/octet-stream"),
            ).execute()
            print("  субтитры загружены")
        except HttpError as e:
            print(f"  субтитры загрузить не удалось: {e}")

    if meta.get("playlist_id"):
        try:
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": meta["playlist_id"],
                "resourceId": {"kind": "youtube#video", "videoId": response["id"]}}}).execute()
            print("  добавлено в плейлист")
        except HttpError as e:
            print(f"  в плейлист добавить не удалось: {e}")

    return response["id"]


# ---------- команды ----------

def apply_args(meta, args):
    for field in ("title", "description", "privacy", "publish_at", "thumbnail"):
        val = getattr(args, field, None)
        if val is not None:
            meta[field] = val
    if getattr(args, "tags", None):
        meta["tags"] = [t.strip() for t in args.tags.split(",") if t.strip()]
    return meta


def local_meta(video, args):
    """Метаданные для файла с диска: --meta, иначе <видео>.json рядом, иначе youtube/<видео>.json."""
    video = Path(video)
    candidates = [Path(args.meta)] if getattr(args, "meta", None) else [
        video.with_suffix(".json"), video.parent / "youtube" / (video.stem + ".json")]
    meta = {}
    for c in candidates:
        if c.exists():
            meta = json.loads(c.read_text())
            print(f"  метаданные: {c}")
            break
    apply_args(meta, args)
    meta.setdefault("title", video.stem)
    return meta


def process_local(video, args):
    video = Path(video).expanduser().resolve()
    if not video.exists():
        sys.exit(f"Нет файла {video}")
    marker = video.with_name(video.name + ".uploaded.json")
    if marker.exists() and not args.force:
        done = json.loads(marker.read_text())
        print(f"Пропускаю {video.name}: уже загружено → https://youtu.be/{done['video_id']}"
              f"{' на канал ' + done['channel']['title'] if done.get('channel') else ''}  (--force чтобы повторить)")
        return
    meta = local_meta(video, args)
    channel_id, channel_title = pick_channel(args.channel or meta.get("channel"))
    print(f"{video}\n  канал:    {channel_title} | {channel_id}\n  название: {meta['title']}\n  доступ:   {meta.get('privacy', 'private')}")
    if args.dry_run:
        return
    video_id = upload_to_youtube(youtube_client(channel_id), video, meta)
    marker.write_text(json.dumps({"video_id": video_id, "source": str(video), "meta": meta,
                                  "channel": {"id": channel_id, "title": channel_title}}, ensure_ascii=False))
    print(f"  готово: https://youtu.be/{video_id}")


def video_info(yt, ids):
    """Название, доступ и дата публикации роликов по их id."""
    res = yt.videos().list(part="snippet,status", id=",".join(ids)).execute()
    found = {v["id"]: v for v in res.get("items", [])}
    for vid in ids:
        v = found.get(vid)
        if not v:
            print(f"{vid}  — не найден (удалён или чужой канал)")
            continue
        print(f"{vid}  {v['status']['privacyStatus']:<8}  {v['snippet']['publishedAt'][:10]}  {v['snippet']['title']}")


def update_video(yt, video_id, meta, dry_run=False):
    """Меняет название, описание и теги уже загруженного ролика; категорию и языки сохраняет.

    videos.update заменяет snippet целиком, поэтому сначала читаем текущий.
    """
    res = yt.videos().list(part="snippet", id=video_id).execute()
    if not res.get("items"):
        sys.exit(f"Ролик {video_id} не найден на этом канале")
    old = res["items"][0]["snippet"]
    snippet = {k: old[k] for k in ("title", "description", "tags", "categoryId",
                                    "defaultLanguage", "defaultAudioLanguage") if k in old}
    if meta.get("title"):
        snippet["title"] = meta["title"][:100]
    if "description" in meta:
        snippet["description"] = meta["description"][:5000]
    if meta.get("tags"):
        snippet["tags"] = meta["tags"]
    print(f"{video_id}: «{old['title']}»")
    print(f"  название: {'не меняется' if snippet['title'] == old['title'] else snippet['title']}")
    print(f"  описание: {len(old.get('description', ''))} → {len(snippet.get('description', ''))} символов")
    print("  первые строки:\n    " + "\n    ".join(snippet.get("description", "").splitlines()[:3]))
    if dry_run:
        return
    yt.videos().update(part="snippet", body={"id": video_id, "snippet": snippet}).execute()
    print(f"  обновлено: https://youtu.be/{video_id}")


def set_captions(yt, video_id, path, language="ru", name="Русский", dry_run=False):
    """Заменяет дорожку субтитров ролика (тот же язык и название) или добавляет новую."""
    items = yt.captions().list(part="snippet", videoId=video_id).execute().get("items", [])
    for c in items:
        sn = c["snippet"]
        print(f"  дорожка {c['id']}: {sn['language']} «{sn.get('name', '')}» {sn.get('trackKind', '')}")
    same = [c for c in items if c["snippet"]["language"] == language
            and c["snippet"].get("name", "") == name and c["snippet"].get("trackKind") != "asr"]
    media = MediaFileUpload(str(path), mimetype="application/octet-stream")
    if dry_run:
        print(f"  {'заменю ' + same[0]['id'] if same else 'добавлю новую дорожку'} из {path}")
        return
    if same:
        yt.captions().update(part="snippet", body={"id": same[0]["id"], "snippet": {"isDraft": False}},
                             media_body=media).execute()
        print(f"  дорожка {same[0]['id']} заменена")
    else:
        yt.captions().insert(part="snippet", body={"snippet": {"videoId": video_id, "language": language,
                                                               "name": name, "isDraft": False}},
                             media_body=media).execute()
        print("  дорожка добавлена")


def main():
    p = argparse.ArgumentParser(description="Загрузка видео на YouTube")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("auth", help="ключи в keyring и подключённые каналы")
    sp.add_argument("action", choices=["status", "login", "import"])
    sp.add_argument("--client-secret", help="для import: JSON OAuth-клиента")
    sp.add_argument("--token", help="для import: JSON токена")

    sp = sub.add_parser("info", help="название и доступ роликов по id")
    sp.add_argument("ids", nargs="+")
    sp = sub.add_parser("update", help="обновить название, описание и теги уже загруженного ролика")
    sp.add_argument("video_id")
    sp.add_argument("--meta", required=True, help="JSON с title / description / tags")
    sp.add_argument("--dry-run", action="store_true", help="только показать, что изменится")

    sp = sub.add_parser("captions", help="заменить (или добавить) субтитры уже загруженного ролика")
    sp.add_argument("video_id")
    sp.add_argument("srt")
    sp.add_argument("--language", default="ru")
    sp.add_argument("--name", default="Русский")
    sp.add_argument("--dry-run", action="store_true")

    sp = sub.add_parser("upload", help="загрузить видео с диска")
    sp.add_argument("video", help="путь к файлу")
    sp.add_argument("--local", action="store_true", help=argparse.SUPPRESS)  # старый флаг, ничего не меняет
    sp.add_argument("--meta", help="путь к JSON с метаданными")
    sp.add_argument("--title")
    sp.add_argument("--description")
    sp.add_argument("--tags", help="через запятую")
    sp.add_argument("--thumbnail", help="путь к обложке (jpg/png)")
    sp.add_argument("--publish-at", dest="publish_at", help="ISO-время, напр. 2026-12-05T10:00:00Z")
    sp.add_argument("--privacy", choices=["private", "unlisted", "public"])
    sp.add_argument("--force", action="store_true", help="загрузить, даже если уже загружено")
    sp.add_argument("--dry-run", action="store_true", help="только показать, ничего не загружать")

    for name in ("info", "update", "captions", "upload"):
        sub.choices[name].add_argument("--channel", help="id или часть названия; обязателен, если каналов несколько")

    args = p.parse_args()

    if args.cmd == "auth":
        auth(args)
        return

    if args.cmd == "info":
        video_info(youtube_client(pick_channel(args.channel)[0]), args.ids)
        return
    if args.cmd == "update":
        meta = json.loads(Path(args.meta).read_text())
        channel_id, title = pick_channel(args.channel or meta.get("channel"))
        print(f"канал: {title} | {channel_id}")
        update_video(youtube_client(channel_id), args.video_id, meta, dry_run=args.dry_run)
        return

    if args.cmd == "captions":
        channel_id, title = pick_channel(args.channel)
        print(f"канал: {title} | {channel_id}")
        set_captions(youtube_client(channel_id), args.video_id, args.srt, args.language, args.name, args.dry_run)
        return

    process_local(args.video, args)


if __name__ == "__main__":
    main()
