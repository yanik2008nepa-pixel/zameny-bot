"""Plants vs Zombies в мини-приложении Telegram: раздача файлов эмулятора (папка pvz/) и облачное сохранение прогресса.

Эмулятор (freej2me-web на CheerpJ) работает целиком в браузере телефона. Сервер лишь отдаёт файлы и хранит копию
файлов сохранений игры, чтобы прогресс не терялся, если память браузера очистили или игрок сменил устройство.
"""
import base64
import hashlib
import io
import logging
import mimetypes
import os
import re
import time
import zipfile

from chess_web import ApiError

log = logging.getLogger("pvz")

APP_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,80}$")
MAX_FILES = 200
MAX_BYTES = 150_000            # суммарный размер файлов сохранения (они лежат в общей базе бота и её копии на Gist, поэтому лимит скромный)
TYPES = {".wasm": "application/wasm", ".jar": "application/java-archive", ".js": "text/javascript; charset=utf-8",
         ".html": "text/html; charset=utf-8"}


def clean_snapshot(data) -> dict:
    """Проверяет присланный снимок сохранений; возвращает {"app", "files"} или бросает ApiError."""
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        raise ApiError(400, "Неправильный запрос.")
    app = data.get("app")
    if not isinstance(app, str) or not APP_RE.match(app):
        raise ApiError(400, "Неправильный запрос.")
    files, total = {}, 0
    for rel, b64 in data["files"].items():
        if (not isinstance(rel, str) or not isinstance(b64, str) or not 0 < len(rel) <= 200
                or rel.startswith("/") or "\\" in rel or any(part in ("", ".", "..") for part in rel.split("/"))):
            raise ApiError(400, "Неправильный запрос.")
        try:
            raw = base64.b64decode(b64, validate=True)
        except ValueError:
            raise ApiError(400, "Неправильный запрос.")
        total += len(raw)
        files[rel] = b64
    if not files or len(files) > MAX_FILES or total > MAX_BYTES:
        raise ApiError(400, "Сохранение пустое или слишком большое.")
    return {"app": app, "files": files}


def prepare_site(folder: str, extract_to: str):
    """Где лежат файлы эмулятора: готовая папка pvz рядом с ботом или (если её нет) распаковка из pvz_data.py.
    Возвращает путь к папке или None, если файлов нет."""
    if os.path.isfile(os.path.join(folder, "index.html")):
        return folder
    try:
        import pvz_data
    except ImportError:
        return None
    mark = hashlib.sha256(pvz_data.DATA.encode()).hexdigest()
    mark_file = os.path.join(extract_to, ".version")
    try:
        if os.path.isfile(os.path.join(extract_to, "index.html")) and open(mark_file).read() == mark:
            return extract_to
    except OSError:
        pass
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(pvz_data.DATA))) as z:
        z.extractall(extract_to)
    with open(mark_file, "w") as f:
        f.write(mark)
    return extract_to


def register(app, service, site_dir: str, load, store):
    """site_dir - папка с эмулятором; load(uid) -> снимок или None; store(uid, снимок) - сохранить (в базу бота)."""
    from aiohttp import web

    root = os.path.realpath(site_dir)

    async def redirect(request):
        raise web.HTTPFound("/pvz/")

    async def static(request):
        tail = request.match_info.get("tail", "") or "index.html"
        path = os.path.realpath(os.path.join(root, tail))
        if not (path == root or path.startswith(root + os.sep)) or not os.path.isfile(path):
            raise web.HTTPNotFound()
        resp = web.FileResponse(path)     # умеет Range-запросы, они нужны эмулятору для jar-файлов
        ext = os.path.splitext(path)[1].lower()
        resp.content_type = (TYPES.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream").split(";")[0]
        big = ext in (".jar", ".wasm")
        resp.headers["Cache-Control"] = "public, max-age=86400" if big else "no-cache"
        return resp

    def user_of(request) -> dict:
        return service.auth(request.headers.get("X-Init-Data", ""))

    async def get_save(request):
        user = user_of(request)
        snap = load(user["id"])
        return web.json_response({"snapshot": {k: snap[k] for k in ("app", "files", "ts")} if snap else None},
                                 headers={"Cache-Control": "no-store"})

    async def put_save(request):
        user = user_of(request)
        snap = clean_snapshot(await request.json())
        old = load(user["id"])
        if old and old.get("files") == snap["files"] and old.get("app") == snap["app"]:
            return web.json_response({"ok": True, "same": True})
        snap["ts"] = int(time.time())
        if old:                                     # прошлую версию держим про запас
            snap["prev"] = {k: old[k] for k in ("app", "files", "ts") if k in old}
        store(user["id"], snap)
        log.info("pvz: сохранение пользователя %s (%d файлов)", user["id"], len(snap["files"]))
        return web.json_response({"ok": True})

    app.router.add_get("/pvz", redirect)
    app.router.add_get("/pvz/{tail:.*}", static)
    app.router.add_get("/api/pvz/save", get_save)
    app.router.add_post("/api/pvz/save", put_save)
