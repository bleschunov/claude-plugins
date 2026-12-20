# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "boto3[crt]",
#     "google-api-python-client",
#     "google-auth-oauthlib",
#     "keyring",
# ]
# ///
"""Загрузка видео на YouTube с диска (--local) или из S3 (бакет из YOUTUBE_S3_BUCKET).

Ключ OAuth и токен лежат в системном keyring (на Маке — Связка ключей), служба «youtube-upload»:
записи client_secret и token. Файлов с секретами рядом со скриптом нет.

    uv run youtube_upload.py auth status                 # что есть в keyring и какой канал подключён
    uv run youtube_upload.py auth login                  # войти заново / сменить канал (откроется браузер)
    uv run youtube_upload.py auth import --client-secret client_secret.json [--token token.json]
    uv run youtube_upload.py upload video.mp4 --local --title "Название" [--dry-run]
    uv run youtube_upload.py list | upload-all           # из S3

Метаданные можно положить рядом с видео файлом video.json:
    {"title": "...", "description": "...", "tags": ["..."],
     "privacy": "private", "publish_at": "2026-12-05T10:00:00Z"}
Параметры командной строки важнее JSON.

После загрузки пишется отметка с id ролика (video.mp4.uploaded.json рядом с файлом или
youtube/.uploaded/<имя>.json в S3), чтобы не загрузить одно и то же дважды.
"""

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import boto3
import keyring
from botocore.exceptions import ClientError
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

BUCKET = os.environ.get("YOUTUBE_S3_BUCKET")
PREFIX = os.environ.get("YOUTUBE_S3_PREFIX", "youtube/").strip("/") + "/"
MARKER_PREFIX = PREFIX + ".uploaded/"
AWS_PROFILE = os.environ.get("AWS_PROFILE")
AWS_REGION = os.environ.get("AWS_REGION")

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
# субтитры (captions.insert) и плейлисты требуют расширенного доступа
SCOPES_FULL = SCOPES + ["https://www.googleapis.com/auth/youtube.force-ssl"]
KEYRING_SERVICE = "youtube-upload"
CHUNK = 16 * 1024 * 1024


# ---------- S3 ----------

def s3_client():
    if not BUCKET:
        sys.exit("Не задан YOUTUBE_S3_BUCKET. Для файла с диска добавь --local")
    return boto3.Session(profile_name=AWS_PROFILE, region_name=AWS_REGION).client("s3")


def list_videos(s3):
    keys = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=PREFIX):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.startswith(MARKER_PREFIX):
                continue
            if Path(key).suffix.lower() in VIDEO_EXTS:
                keys.append((key, obj["Size"]))
    return keys


def marker_key(video_key):
    return MARKER_PREFIX + Path(video_key).name + ".json"


def read_json(s3, key):
    try:
        body = s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            return None
        raise
    return json.loads(body)


def download(s3, key, dest):
    size = s3.head_object(Bucket=BUCKET, Key=key)["ContentLength"]
    done = 0

    def progress(n):
        nonlocal done
        done += n
        print(f"\r  S3 → диск: {done / size:6.1%} ({done >> 20} / {size >> 20} МБ)", end="", flush=True)

    s3.download_file(BUCKET, key, str(dest), Callback=progress)
    print()


# ---------- YouTube ----------

def load_secret(name):
    raw = keyring.get_password(KEYRING_SERVICE, name)
    return json.loads(raw) if raw else None


def save_secret(name, text):
    keyring.set_password(KEYRING_SERVICE, name, text)


def login(scopes=SCOPES_FULL):
    config = load_secret("client_secret")
    if not config:
        sys.exit("В keyring нет OAuth-клиента. Скачай его (тип Desktop app) из Google Cloud Console и выполни: "
                 "auth import --client-secret <файл>")
    creds = InstalledAppFlow.from_client_config(config, scopes).run_local_server(port=0)
    save_secret("token", creds.to_json())
    return creds


def youtube_client(scopes=SCOPES):
    info = load_secret("token")
    granted = (info or {}).get("scopes") or []
    if not set(scopes) <= set(granted):
        creds = login(sorted(set(SCOPES_FULL) | set(granted)))
    else:
        # берём все выданные права, иначе после обновления токена сохранится урезанный список
        creds = Credentials.from_authorized_user_info(info, granted)
        if not creds.valid:
            try:
                creds.refresh(Request())
            except RefreshError as e:
                sys.exit(f"Токен YouTube больше не действует ({e}). Войти заново: auth login")
            save_secret("token", creds.to_json())
    return build("youtube", "v3", credentials=creds)


def auth(args):
    if args.action == "import":
        if not (args.client_secret or args.token):
            sys.exit("Укажи --client-secret и/или --token")
        for name, path in (("client_secret", args.client_secret), ("token", args.token)):
            if path:
                data = json.loads(Path(path).expanduser().read_text())
                if ("installed" if name == "client_secret" else "refresh_token") not in data:
                    sys.exit(f"{path}: не похоже на {name}")
                save_secret(name, json.dumps(data))
                print(f"{name}: записан в keyring")
        return
    if args.action == "login":
        login()
    for name in ("client_secret", "token"):
        print(f"{name}: {'есть' if load_secret(name) else 'НЕТ'}")
    if load_secret("token"):
        items = youtube_client(SCOPES_FULL).channels().list(part="snippet,status", mine=True).execute().get("items", [])
        for c in items:
            print(f"канал: {c['snippet']['title']} | {c['id']} | видео длиннее 15 минут: "
                  f"{c['status'].get('longUploadsStatus')}")
        if not items:
            print("канал: у этого аккаунта канала нет")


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

def build_meta(s3, key, args):
    meta = read_json(s3, str(Path(key).with_suffix(".json"))) or {}
    for field in ("title", "description", "privacy", "publish_at", "thumbnail"):
        val = getattr(args, field, None)
        if val is not None:
            meta[field] = val
    if getattr(args, "tags", None):
        meta["tags"] = [t.strip() for t in args.tags.split(",") if t.strip()]
    meta.setdefault("title", Path(key).stem)
    return meta


def process(s3, yt, key, args):
    if not key.startswith(PREFIX):
        key = PREFIX + key
    done = read_json(s3, marker_key(key))
    if done and not args.force:
        print(f"Пропускаю {key}: уже загружено → https://youtu.be/{done['video_id']}  (--force чтобы повторить)")
        return

    meta = build_meta(s3, key, args)
    print(f"{key}\n  название: {meta['title']}\n  доступ:   {meta.get('privacy', 'private')}")
    if args.dry_run:
        return

    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / Path(key).name
        download(s3, key, local)
        video_id = upload_to_youtube(yt, local, meta)

    s3.put_object(
        Bucket=BUCKET,
        Key=marker_key(key),
        Body=json.dumps({"video_id": video_id, "source": key, "meta": meta}, ensure_ascii=False).encode(),
        ContentType="application/json",
    )
    print(f"  готово: https://youtu.be/{video_id}")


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


def process_local(yt, video, args):
    video = Path(video).expanduser().resolve()
    if not video.exists():
        sys.exit(f"Нет файла {video}")
    marker = video.with_name(video.name + ".uploaded.json")
    if marker.exists() and not args.force:
        done = json.loads(marker.read_text())
        print(f"Пропускаю {video.name}: уже загружено → https://youtu.be/{done['video_id']}  (--force чтобы повторить)")
        return
    meta = local_meta(video, args)
    print(f"{video}\n  название: {meta['title']}\n  доступ:   {meta.get('privacy', 'private')}")
    if args.dry_run:
        return
    video_id = upload_to_youtube(yt, video, meta)
    marker.write_text(json.dumps({"video_id": video_id, "source": str(video), "meta": meta}, ensure_ascii=False))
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

    sp = sub.add_parser("auth", help="ключи в keyring и подключённый канал")
    sp.add_argument("action", choices=["status", "login", "import"])
    sp.add_argument("--client-secret", help="для import: JSON OAuth-клиента")
    sp.add_argument("--token", help="для import: JSON токена")

    sub.add_parser("list", help="показать видео в s3://.../youtube/ и что уже загружено")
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

    for name, help_ in (("upload", "загрузить одно видео"), ("upload-all", "загрузить все ещё не загруженные")):
        sp = sub.add_parser(name, help=help_)
        if name == "upload":
            sp.add_argument("key", help="ключ в S3 (youtube/video.mp4 или video.mp4) или путь к файлу с --local")
            sp.add_argument("--local", action="store_true", help="грузить файл с диска, без S3")
            sp.add_argument("--meta", help="с --local: путь к JSON с метаданными")
            sp.add_argument("--title")
            sp.add_argument("--description")
            sp.add_argument("--tags", help="через запятую")
            sp.add_argument("--thumbnail", help="локальный путь к обложке (jpg/png)")
            sp.add_argument("--publish-at", dest="publish_at", help="ISO-время, напр. 2026-12-05T10:00:00Z")
        sp.add_argument("--privacy", choices=["private", "unlisted", "public"])
        sp.add_argument("--force", action="store_true", help="загрузить, даже если уже загружено")
        sp.add_argument("--dry-run", action="store_true", help="только показать, ничего не загружать")

    args = p.parse_args()

    if args.cmd == "auth":
        auth(args)
        return

    if args.cmd == "info":
        video_info(youtube_client(SCOPES_FULL), args.ids)
        return
    if args.cmd == "update":
        meta = json.loads(Path(args.meta).read_text())
        update_video(youtube_client(SCOPES_FULL), args.video_id, meta, dry_run=args.dry_run)
        return

    if args.cmd == "captions":
        set_captions(youtube_client(SCOPES_FULL), args.video_id, args.srt, args.language, args.name, args.dry_run)
        return

    if getattr(args, "local", False):
        meta = local_meta(args.key, args)
        yt = None if args.dry_run else youtube_client(
            SCOPES_FULL if (meta.get("captions") or meta.get("playlist_id")) else SCOPES)
        process_local(yt, args.key, args)
        return

    s3 = s3_client()

    if args.cmd == "list":
        videos = list_videos(s3)
        if not videos:
            print(f"В s3://{BUCKET}/{PREFIX} видео нет")
        for key, size in videos:
            done = read_json(s3, marker_key(key))
            mark = f"✓ https://youtu.be/{done['video_id']}" if done else "—"
            print(f"{size >> 20:>8} МБ  {key}  {mark}")
        return

    keys = [args.key] if args.cmd == "upload" else [k for k, _ in list_videos(s3)]
    yt = None
    if not args.dry_run:
        need_full = any((lambda m: m.get("captions") or m.get("playlist_id"))(
            build_meta(s3, k if k.startswith(PREFIX) else PREFIX + k, args)) for k in keys)
        yt = youtube_client(SCOPES_FULL if need_full else SCOPES)
    for key in keys:
        process(s3, yt, key, args)


if __name__ == "__main__":
    main()
