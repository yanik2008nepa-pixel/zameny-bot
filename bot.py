"""Telegram-бот: замены для группы 01-24 из PDF на Яндекс Диске.

Команды в чате:
  Другое            - меню с разделами: Расписание, Уведомления, Помощь (то же самое: /menu)
  Замены            - замены на завтра
  Замены 05.10      - замены на конкретную дату (или день недели: Замены пятница)
  Пары завтра       - расписание с заменами; можно "Пары пн", "Пары 05.10", "Пары послезавтра"
  Расписание        - (в меню «Другое») кнопки Пн-Сб: расписание дня без замен, оттуда же можно открыть замены
  Уведомления       - (в меню «Другое») настройки: замены (вкл/выкл), расписание на день (по умолчанию 7:00) и расписание на завтра
                      (по умолчанию 20:00): у обоих расписаний вкл/выкл и своё время
  /stats            - статистика (только для ADMIN_IDS)
  /send текст       - рассылка всем подписчикам (только для ADMIN_IDS)
  /sendall текст    - рассылка всем, кто пользовался ботом (только для ADMIN_IDS)
  /msg id текст     - личное сообщение одному пользователю (только для ADMIN_IDS)
  /ban id [срок]    - заблокировать пользователя, срок: 30m, 12h, 7d (без срока - навсегда)
  /unban id         - разблокировать
  /banlist          - список заблокированных
  /admin            - панель админа с кнопками (создать ключ, список, вкл/выкл проверки) (только для ADMIN_IDS)
  /key [срок] [кол-во] - создать одноразовый ключ: /key, /key 7d, /key 30d 10 (только для ADMIN_IDS)
  /grantall срок [notify] - выдать доступ СРАЗУ ВСЕМ, кто пользовался ботом (без ключей): /grantall навсегда, /grantall 30d
  /keys             - список ключей
  /users [no]       - список всех пользователей бота (no - только без доступа)
  /delkey КЛЮЧ      - удалить ключ;  /revoke id - забрать доступ у человека
  /access on|off    - включить/выключить проверку ключа (on all - сбросить доступ даже у тех, кто вводил ключ)
  /backup           - прислать файл с данными; файл с подписью /restore - вернуть данные
  /unbankey [кол-во] - ключ разбана: снимает бан, блокировку за частый спам или мут (только для ADMIN_IDS)
  /broadcast on|off - включить/выключить рассылку замен в личку и в группы (по умолчанию выключена) (только для ADMIN_IDS)
  /site [дата]      - что бот видит на сайте колледжа: ссылки и найденные файлы замен (диагностика) (только для ADMIN_IDS)
  /setfile ссылка   - добавить ссылку на файл/папку Google Диска как источник замен; /clearfiles - убрать (только для ADMIN_IDS)
  /roomsoff         - выключить кабинеты на перемене до 00:00 с уведомлением включившим; повторно - вернуть (только для ADMIN_IDS)
  /roomcheck [дата] - диагностика кабинетов на перемене: что бот видит и что отправит по каждой перемене (только для ADMIN_IDS)
  /roomtest [каб.]  - показать пример сообщения «кабинет на перемене» (только для ADMIN_IDS)
  /mykey            - свой статус доступа
  /chess (/checkers) - шахматы и шашки (мини-приложение): с ботом или с другом (по ссылке или коду приглашения); то же в «⚙️ Другое» → «♟ Шахматы и шашки»
Группы и каналы: бота можно добавить в группу/канал - там он ничего не отвечает, только шлёт уведомления о заменах.
  фото замен        - (только ADMIN_IDS) пришли боту фото листа замен: бот прочитает группу, покажет предпросмотр и по кнопке
                      разошлёт фото + «Пары на дату». Без подписи - на завтра (в сб/вс - на понедельник); подпись «19.12», «пн», «сегодня» задаёт день.
                      Нужен ключ: GEMINI_API_KEY (бесплатно, aistudio.google.com) и/или ANTHROPIC_API_KEY; VISION_PROVIDER=auto|gemini|claude;
                      модели: GEMINI_MODEL, VISION_MODEL; предпросмотр можно отключить: PHOTO_CONFIRM=0
  debug             - как бот разобрал файл (для проверки)
"""
import asyncio
import base64
import difflib
import io
import json
import logging
import os
import random
import re
import secrets
import threading
import time
from html import escape as esc_html, unescape
from html.parser import HTMLParser
from collections import defaultdict, deque
from datetime import date, datetime, timedelta
from datetime import time as dtime
from urllib.parse import quote, unquote, urljoin
from zoneinfo import ZoneInfo

import pdfplumber
import requests
from telegram import (InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, ReplyKeyboardMarkup,
                      ReplyKeyboardRemove, Update, WebAppInfo)
from telegram.error import BadRequest, ChatMigrated, Forbidden
from telegram.ext import (Application, ApplicationHandlerStop, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, TypeHandler, filters)

try:  # шахматы и шашки (мини-приложение): нужны файлы chess_engine.py, checkers_engine.py, chess_web.py, chess_app.html рядом и пакет aiohttp
    import hashlib
    from aiohttp import web as aio_web
    import chess_web
    CHESS_IMPORT_ERROR = ""
except ImportError as _chess_err:  # без них бот работает как раньше, только без шахмат
    CHESS_IMPORT_ERROR = str(_chess_err)

try:  # Plants vs Zombies - отдельный необязательный модуль: без него шахматы и всё остальное работают как раньше
    import pvz_web
except ImportError:
    pvz_web = None

BOT_TOKEN = os.environ["BOT_TOKEN"]
DISK_URL = os.environ.get("DISK_URL", "https://disk.yandex.by/d/mfUQ5pAX_ScALw")
SITE_URL = os.environ.get("SITE_URL", "https://kso.minsk.edu.by/ru/main.aspx?guid=1321").strip()  # сайт колледжа, раздел «Замены»; пусто = не использовать
SITE_URLS = [u for u in re.split(r"[\s,]+", SITE_URL) if u]  # можно несколько адресов через запятую или пробел
SITE_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                "Accept-Language": "ru,en;q=0.8"}
GROUP_NAME = os.environ.get("GROUP_NAME", "01-24")  # как в блоке "Информационный час"
GROUP_CODE = os.environ.get("GROUP_CODE", "124")    # как в первой колонке таблицы

TZ = ZoneInfo("Europe/Minsk")
API = "https://cloud-api.yandex.net/v1/disk/public/resources"
DAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
SKIP = {"√", "✓"}  # значок "как выше"
MENU_BUTTON = "⚙️ Другое"
GAMES_BUTTON = "🎮 Игры"
DZ_BUTTON = "📝 Дифзачет"    # тест по УиСПИ: админам всегда, остальным по отдельному ключу
KB_VERSION = 4   # номер раскладки нижних кнопок: увеличь, когда меняешь KEYBOARD, и бот обновит кнопки у всех
QUICK_BUTTON = "⚡ Быстро"   # открывает 3 кнопки: Замены, Пары завтра, Пары сегодня
KEYBOARD = ReplyKeyboardMarkup(
    [[DZ_BUTTON, QUICK_BUTTON], [GAMES_BUTTON, MENU_BUTTON]], resize_keyboard=True, is_persistent=True
)  # кнопки внизу; Расписание, Уведомления и Помощь спрятаны в меню «Другое»
MENU_BACK = "menu:o"        # callback_data кнопки «Назад»: возвращает в меню «Другое»
BACK_LABEL = "↩️ Назад"

# Расписание группы по дням недели (0 = понедельник ... 5 = суббота).
# Номер в списке = номер урока (1-й элемент = урок 1). Пустая строка = урока нет.
SCHEDULE = {
    0: ["УП Измерительная"] * 6,
    1: ["", "", "Электропривод", "Электропривод", "Основы автоматики", "Основы автоматики",
        "Деловые коммуникации", "Физ.культ. и здоровье"],
    2: ["Электронная техника", "Электронная техника", "Цифр.и микропр.техника", "Цифр.и микропр.техника",
        "УиСПИ", "УиСПИ"],
    3: ["Цифр.и микропр.техника", "Цифр.и микропр.техника", "Осн.теории надежности", "Осн.теории надежности",
        "МиСИ", "МиСИ", "Деловые коммуникации", "Физ.культ. и здоровье"],
    4: ["Основы автоматики", "Основы автоматики", "Электронная техника", "Электронная техника",
        "Электропривод", "Электропривод"],
    5: ["", "", "Основы автоматики", "Основы автоматики", "МНиЭПА", "МНиЭПА", "МНиЭПА",
        "Физ.культ. и здоровье"],
}

# ---------- Расписание звонков ----------
# Пн, вт, ср, пт и суббота - одно расписание, четверг отличается (другие перерывы, информационный час, до 10 уроков).
SHOW_TIMES = False  # True - писать время пар в «Пары сегодня/завтра» и в напоминаниях; False - не писать
BELLS_STD = {1: ("08:15", "09:00"), 2: ("09:10", "09:55"), 3: ("10:15", "11:00"), 4: ("11:20", "12:05"),
             5: ("12:15", "13:00"), 6: ("13:10", "13:55"), 7: ("14:05", "14:50"), 8: ("15:00", "15:45")}
BELLS_THU = {1: ("08:15", "09:00"), 2: ("09:10", "09:55"), 3: ("10:05", "10:50"), 4: ("11:10", "11:55"),
             5: ("12:15", "13:00"), 6: ("14:00", "14:45"), 7: ("14:55", "15:40"), 8: ("15:50", "16:35"),
             9: ("16:45", "17:30"), 10: ("17:40", "18:25")}
INFO_HOUR_THU = ("13:20", "13:50")   # информационный час бывает по звонкам только в четверг
BELLS_TEXT_STD = """8:10–8:15 — линейка
8:15–9:00 — 1 урок
9:00–9:10 — перерыв
9:10–9:55 — 2 урок
9:55–10:15 — перерыв (обед 1 смена)
10:15–11:00 — 3 урок
11:00–11:20 — перерыв (обед 2 смена)
11:20–12:05 — 4 урок
12:05–12:15 — перерыв
12:15–13:00 — 5 урок
13:00–13:10 — перерыв
13:10–13:55 — 6 урок
13:55–14:05 — перерыв
14:05–14:50 — 7 урок
14:50–15:00 — перерыв
15:00–15:45 — 8 урок"""
BELLS_TEXT_THU = """8:10–8:15 — линейка
8:15–9:00 — 1 урок
9:00–9:10 — перерыв
9:10–9:55 — 2 урок
9:55–10:05 — перерыв
10:05–10:50 — 3 урок
10:50–11:10 — перерыв (обед 1 смена)
11:10–11:55 — 4 урок
11:55–12:15 — перерыв (обед 2 смена)
12:15–13:00 — 5 урок
13:00–13:20 — перерыв (обед 3 смена)
13:20–13:50 — информационный час
13:50–14:00 — перерыв
14:00–14:45 — 6 урок
14:45–14:55 — перерыв
14:55–15:40 — 7 урок
15:40–15:50 — перерыв
15:50–16:35 — 8 урок
16:35–16:45 — перерыв
16:45–17:30 — 9 урок
17:30–17:40 — перерыв
17:40–18:25 — 10 урок"""


def bells_for(day):
    return BELLS_THU if day is not None and day.weekday() == 3 else BELLS_STD


def bell_range(day, nums):
    """Время пары: «10:05–10:50»; у нескольких пар подряд - время каждой через запятую (между ними бывают
    большие перерывы и информационный час): «10:05–10:50, 11:10–11:55». Нет в звонках - пустая строка."""
    b = bells_for(day)
    if not SHOW_TIMES or any(n not in b for n in nums):
        return ""
    return ", ".join(f"{b[n][0].lstrip('0')}–{b[n][1].lstrip('0')}" for n in nums)


def bells_message(thursday: bool) -> str:
    head = "🔔 Расписание звонков — четверг" if thursday else "🔔 Расписание звонков — пн, вт, ср, пт, сб"
    return head + "\n\n" + (BELLS_TEXT_THU if thursday else BELLS_TEXT_STD)


# База преподавателей по расписанию группы: предмет -> фамилия. Нужна, чтобы у пар, которых нет в файле замен,
# найти кабинет преподавателя в боковой панели файла. Предмет пишется как в SCHEDULE (регистр, точки и пробелы не важны).
# Хочешь добавить преподавателя: ("Предмет", "Фамилия"). Предмета нет в списке - кабинет у такой пары не пишем.
TEACHERS = [
    ("Деловые коммуникации", "Друщиц"),
    ("Электропривод", "Короткая"),
    ("Основы автоматики", "Царикевич"),
    ("Осн.теории надежности", "Царикевич"),
    ("Основы теории надежности", "Царикевич"),
    ("Электронная техника", "Окулич"),
    ("УиСПИ", "Окулич"),
    ("МиСИ", "Окулич"),
    ("МНиЭПА", "Окулич"),
    ("Цифр.и микропр.техника", "Кузьмич"),
    ("Защ нас. и терр от ЧС", "Стрига"),
]


# Кабинеты преподавателей, которые почти всегда одни и те же. Используются, только если в файле замен у преподавателя
# на этом уроке кабинета нет. Ключ - фамилия.
DEFAULT_ROOMS = {"окулич": "218", "короткая": "219", "стрига": "205"}


def _subj_key(x):
    return re.sub(r"[^а-яa-z0-9]", "", x.lower().replace("ё", "е"))


TEACHER_OF = {_subj_key(k): v for k, v in TEACHERS}
# Предметы с постоянным местом, независимо от преподавателя (если в файле замен кабинета нет).
SUBJECT_ROOMS = {_subj_key("Физ.культ. и здоровье"): "спортзал"}

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("zameny")

# ---------- Данные (подписчики, статистика, ключи) ----------
# Хранятся в JSON-файле. На бесплатном Render диск стирается при перезапуске, поэтому
# данные дополнительно (и автоматически) дублируются в приватный GitHub Gist, если заданы
# переменные GITHUB_TOKEN и GIST_ID. Подписчиков можно продублировать и в CHAT_IDS (id через запятую).

DATA_FILE = os.environ.get("DATA_FILE", "bot_data.json")
ADMIN_IDS = {int(x) for x in os.environ.get("ADMIN_IDS", "").replace(" ", "").split(",")
             if x.lstrip("-").isdigit()}
CHECK_FAST = max(1, int(os.environ.get("CHECK_FAST", "60")))  # частая проверка (сек): пн-сб в рабочие часы; на Render: CHECK_FAST=10
CHECK_SLOW = 300                      # обычная проверка (сек): в остальное время
FAST_FROM = dtime(8, 0)               # частая проверка с ...
FAST_TO = dtime(16, 0)                # ... до (не включая)
ACCESS_REQUIRED = os.environ.get("ACCESS_REQUIRED", "").lower() in ("1", "true", "on", "yes")  # ключ нужен с самого начала
_last_check = 0.0                     # когда проверяли в последний раз (monotonic)
MORNING_DEFAULT = "07:00"            # когда присылать расписание на день, если человек не выбрал своё время
EVENING_DEFAULT = "20:00"            # когда присылать расписание на завтра по умолчанию
MORNING_GRACE = timedelta(minutes=60)  # если бот проспал нужную минуту, догоняем не позже чем через столько


def new_pref(morning: bool, hhmm: str = MORNING_DEFAULT, evening: bool = False, ehhmm: str = EVENING_DEFAULT) -> dict:
    """Настройки расписаний: на день (morning) и на завтра (evening). Если время сегодня уже прошло, первая отправка будет завтра."""
    now = datetime.now(TZ)
    hm, today = now.time().strftime("%H:%M"), now.date().isoformat()
    return {"morning": morning, "time": hhmm, "last": today if hm >= hhmm else "",
            "evening": evening, "etime": ehhmm, "elast": today if hm >= ehhmm else ""}


def fix_data(d):
    """Добавляет недостающие поля и переносит старые форматы."""
    d.setdefault("subs", [])
    d.setdefault("dz_open", False)  # True - дифзачет открыт без ключей (/dzopen on)
    d.setdefault("dz", {})  # user_id -> {"until": конец доступа к дифзачету (0 = навсегда), "granted"}
    d.setdefault("manual", {})  # дата ISO -> замены, разобранные с фото админа: {changes, info, rooms, photos, ts}
    d.setdefault("kb", {})  # user_id -> версия нижних кнопок, которую бот уже показал этому человеку
    d.setdefault("groups", {})  # chat_id (отрицательный) -> {"title", "type", "added_by"}: группы и каналы, куда шлём только замены
    d.setdefault("notified", {})
    d.setdefault("notified_days", {})  # дата ISO -> {"sig", "text"}: какие файлы замен уже известны, по каждому дню отдельно
    d.setdefault("prefs", {})  # chat_id -> {"morning"/"time"/"last": расписание на день, "evening"/"etime"/"elast": расписание на завтра}
    d.setdefault("stats", {"users": {}, "days": {}})
    d.setdefault("rest", {})   # отдых бота: {"until": "ГГГГ-ММ-ДД"} - до этой даты нет утренних и вечерних напоминаний
    d.setdefault("nozam", {})  # user_id -> время, когда отключили доступ к заменам (игры остаются)
    d.setdefault("banned", {})  # user_id -> {"name": ..., "until": время конца бана или 0 = навсегда}
    d.setdefault("extra_urls", [])  # ссылки на файлы/папки Google Диска, добавленные админом командой /setfile
    d.setdefault("rooms_off", {"day": ""})  # админ выключил «кабинет на перемене» до 00:00 этого дня
    d.setdefault("pvz", {})  # user_id -> снимок сохранений Plants vs Zombies {app, files, ts, prev}
    d.setdefault("broadcast", {"on": False})  # рассылка замен (личка + группы): выключена, пока админ не включит
    acc = d.setdefault("access", {})
    acc.setdefault("required", ACCESS_REQUIRED)  # нужен ли ключ доступа
    acc.setdefault("allowed", {})                # id -> {"until": конец доступа (0 = навсегда), "granted", "warned"}
    acc.setdefault("keys", {})                   # ключ -> {created, dur, max_uses, uses, users}
    if isinstance(acc["allowed"], list):         # старый формат: просто список id
        acc["allowed"] = {str(u): {"until": 0, "granted": 0, "warned": False} for u in acc["allowed"]}
    for k in acc["keys"].values():
        k.setdefault("dur", 0)
        k.setdefault("kind", "access")  # access - даёт доступ, unban - снимает бан
    for uid in os.environ.get("ACCESS_IDS", "").replace(" ", "").split(","):  # запасной список (диск мог стереться)
        if uid.lstrip("-").isdigit():
            acc["allowed"].setdefault(str(int(uid)), {"until": 0, "granted": 0, "warned": False})
    for cid in os.environ.get("CHAT_IDS", "").replace(" ", "").split(","):
        if cid.lstrip("-").isdigit() and int(cid) not in d["subs"]:
            d["subs"].append(int(cid))
    for cid in d["subs"]:  # старые подписчики: расписание на день у них было включено в 7:00
        d["prefs"].setdefault(str(cid), new_pref(True))
    for pr in d["prefs"].values():  # расписание на завтра появилось позже: у старых пользователей оно выключено
        pr.setdefault("evening", False)
        pr.setdefault("etime", EVENING_DEFAULT)
        pr.setdefault("elast", "")
    return d


GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GIST_ID = os.environ.get("GIST_ID", "").strip()
GIST_FILE = "bot_data.json"
GIST_URL = f"https://api.github.com/gists/{GIST_ID}"
GIST_HEADERS = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
_gist_ready = False                  # True, если Gist удалось прочитать (только тогда в него пишем)
_gist_text = [None]                  # последний снимок данных для отправки
_gist_event = threading.Event()
_gist_thread = None


def gist_load():
    """Данные из Gist: dict ({} если файл пуст) или None, если прочитать не вышло (тогда Gist не трогаем)."""
    if not (GITHUB_TOKEN and GIST_ID):
        return None
    for _ in range(3):
        try:
            r = requests.get(GIST_URL, headers=GIST_HEADERS, timeout=15)
            r.raise_for_status()
            f = r.json().get("files", {}).get(GIST_FILE)
            if not f:
                return {}
            text = f.get("content") or ""
            if f.get("truncated"):
                text = requests.get(f["raw_url"], headers=GIST_HEADERS, timeout=15).text
            d = json.loads(text) if text.strip() else {}
            if isinstance(d, dict):
                return d
        except Exception:  # noqa: BLE001
            log.exception("не получилось прочитать Gist")
        time.sleep(2)
    return None


def _gist_worker():
    while True:
        _gist_event.wait()
        time.sleep(2)            # собираем частые изменения в одну отправку
        _gist_event.clear()
        try:
            r = requests.patch(GIST_URL, headers=GIST_HEADERS, timeout=20,
                               json={"files": {GIST_FILE: {"content": _gist_text[0]}}})
            r.raise_for_status()
        except Exception:  # noqa: BLE001
            log.exception("не получилось сохранить копию в Gist, повторю позже")
            _gist_event.set()
            time.sleep(30)


def load_data():
    global _gist_ready
    d = gist_load()
    if d is not None:
        _gist_ready = True
        log.info("Данные читаю из Gist, автосохранение в Gist включено")
    if not d:
        try:
            with open(DATA_FILE, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
    if not (GITHUB_TOKEN and GIST_ID):
        log.warning("GITHUB_TOKEN/GIST_ID не заданы: данные только на диске, Render их может стереть")
    elif not _gist_ready:
        log.error("Gist не прочитался: копию в него не пишу, чтобы не затереть старые данные")
    return fix_data(d)


DATA = load_data()


def save_data():
    global _gist_thread
    try:
        text = json.dumps(DATA, ensure_ascii=False)
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, DATA_FILE)
    except OSError:
        log.exception("не получилось сохранить данные")
    if _gist_ready:
        _gist_text[0] = text
        _gist_event.set()
        if _gist_thread is None or not _gist_thread.is_alive():
            _gist_thread = threading.Thread(target=_gist_worker, daemon=True)
            _gist_thread.start()



# ---------- Яндекс Диск ----------

def list_items():
    r = requests.get(
        API,
        params={"public_key": DISK_URL, "limit": 200, "sort": "-created"},
        timeout=30,
    )
    r.raise_for_status()
    data = r.json()
    if data.get("type") == "file":  # ссылка на один файл
        return [data]
    return data.get("_embedded", {}).get("items", [])


MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
              "сентября", "октября", "ноября", "декабря"]


def date_pattern(day: date):
    """05.10, 5.10.2026, «5 октября» - год игнорируем (иногда пишут не тот)."""
    return re.compile(rf"(?<!\d)0?{day.day}\s*\.\s*0?{day.month}(?!\d)"
                      rf"|(?<!\d)0?{day.day}\s+{MONTHS_GEN[day.month - 1]}", re.I)


class _LinkParser(HTMLParser):
    """Собирает все ссылки страницы: (href, текст ссылки)."""

    def __init__(self):
        super().__init__()
        self.links, self._href, self._text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._text = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


DRIVE_FILE = re.compile(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:[^\"'#]*&)?id=)([\w-]+)")
DRIVE_FOLDER = re.compile(r"drive\.google\.com/(?:drive/(?:u/\d+/)?folders/|embeddedfolderview\?id=|folderview\?id=)([\w-]+)")


_page_down = {}            # адрес -> до какого времени не пробуем (если не отвечал), чтобы не вешать бота ожиданием
_drive_titles = {}         # id файла на Google Диске -> (когда узнали, имя файла)


def all_site_urls() -> list:
    """Страницы сайта из SITE_URL + ссылки на Google Диск, добавленные админом командой /setfile."""
    return SITE_URLS + [u for u in DATA["extra_urls"] if u not in SITE_URLS]


SITE_PROXY = os.environ.get("SITE_PROXY", "").strip()  # свой посредник для сайта колледжа, адрес с {url}, например https://my.host/fetch?u={url}
_last_route = [""]


def fetch_html(url: str):
    """Страница по адресу url. Для сайта колледжа, если напрямую не открывается (с зарубежных серверов он
    часто молчит), пробуем запасные пути: свой посредник SITE_PROXY, затем сервис r.jina.ai."""
    routes = [("напрямую", url, SITE_HEADERS, (6, 15))]
    if "google.com" not in url:
        if SITE_PROXY:
            routes.append(("свой посредник", SITE_PROXY.replace("{url}", quote(url, safe="")), SITE_HEADERS, (8, 30)))
        routes.append(("r.jina.ai", "https://r.jina.ai/" + url, {**SITE_HEADERS, "X-Return-Format": "html"}, (8, 30)))
    last = None
    for name, u, headers, tmo in routes:
        try:
            r = requests.get(u, timeout=tmo, headers=headers)
            r.raise_for_status()
            if r.encoding and r.encoding.lower() in ("iso-8859-1", "latin-1"):
                r.encoding = r.apparent_encoding
            if len(r.text) < 200 and name != "напрямую":
                raise ValueError("пустой ответ")
            _last_route[0] = name
            return (r.url if name == "напрямую" else url), r.text
        except Exception as e:  # noqa: BLE001
            last = e
            log.warning("страница %s не открылась (%s): %r", url, name, e)
    raise last


def drive_title(file_id: str) -> str:
    """Имя файла на Google Диске (например «14.10.2026.pdf»): берём из заголовка страницы просмотра."""
    now = time.time()
    c = _drive_titles.get(file_id)
    if c and now - c[0] < 120:
        return c[1]
    title = ""
    try:
        _, h = fetch_html(f"https://drive.google.com/file/d/{file_id}/view")
        m = re.search(r"<title>(.*?)</title>", h, re.S | re.I)
        title = unescape(m.group(1)).strip() if m else ""
        title = re.sub(r"\s*[-–—]\s*Google\s+(Диск|Drive)\s*$", "", title, flags=re.I)
    except Exception:  # noqa: BLE001
        log.warning("не удалось узнать имя файла на Google Диске %s", file_id)
    _drive_titles[file_id] = (now, title)
    return title


def page_links(page_url: str):
    """Все ссылки страницы (href уже полный, текст) + ссылки из папок Google Диска.
    page_url может быть и прямой ссылкой на файл или папку Google Диска.
    Возвращает (итоговый url, html, ссылки, id папок Диска)."""
    if DRIVE_FILE.search(page_url):
        return page_url, "", [(page_url, "")], []
    m = DRIVE_FOLDER.search(page_url)
    if m:
        final, html, links, folders = page_url, "", [], [m.group(1)]
    else:
        final, html = fetch_html(page_url)
        parser = _LinkParser()
        parser.feed(html)
        links = [(urljoin(final, h), t) for h, t in parser.links
                 if h and not h.startswith(("#", "javascript:", "mailto:"))]
        folders = sorted(set(DRIVE_FOLDER.findall(html)))
    for fid in folders:  # папка Google Диска: читаем список файлов в ней
        try:
            _, fh = fetch_html(f"https://drive.google.com/embeddedfolderview?id={fid}#list")
            fp = _LinkParser()
            fp.feed(fh)
            links += [(h, t) for h, t in fp.links if h]
        except Exception:  # noqa: BLE001
            log.warning("не удалось прочитать папку Google Диска %s", fid)
    return final, html, links, folders


def drive_download_url(url: str):
    m = DRIVE_FILE.search(url)
    return f"https://drive.usercontent.google.com/download?id={m.group(1)}&export=download&confirm=t" if m else None


def site_items(day: date):
    """PDF-файлы замен (с сайта колледжа или напрямую с Google Диска), у которых дата дня есть в
    ссылке или в имени файла. Для файла на Диске без даты в ссылке имя берём со страницы Диска."""
    pat, out, seen, last_err, ok, lookups = date_pattern(day), [], set(), None, False, 0
    for page in all_site_urls():
        if time.time() < _page_down.get(page, 0):
            continue  # недавно не отвечал
        try:
            _, _, links, _ = page_links(page)
            ok = True
        except Exception as e:  # noqa: BLE001
            last_err = e
            _page_down[page] = time.time() + 180
            log.warning("сайт %s недоступен: %r", page, e)
            continue
        for url, text in links:
            name = unquote(url.rsplit("/", 1)[-1].split("?")[0])
            dl = drive_download_url(url)
            if dl is None and DRIVE_FOLDER.search(url):
                continue  # ссылка на папку, а не на файл
            if url in seen:
                continue
            title = text or name
            if not pat.search(f"{text} {name} {unquote(url)}"):
                if not dl or lookups >= 10:
                    continue
                lookups += 1  # в ссылке даты нет: смотрим настоящее имя файла на Диске
                title = drive_title(DRIVE_FILE.search(url).group(1))
                if not pat.search(title):
                    continue
            elif not (dl or ".pdf" in url.lower() or "pdf" in text.lower() or "file" in url.lower()
                      or "download" in url.lower()):
                continue  # ссылка с датой, но не похожая на файл (например, новость)
            seen.add(url)
            out.append({"name": title + ("" if title.lower().endswith(".pdf") else ".pdf"),
                        "site_url": dl or url})
    if not ok and last_err:
        raise last_err
    return out


def site_debug(day: date) -> str:
    """Диагностика: что бот видит на страницах сайта и какие файлы считает заменами."""
    if not all_site_urls():
        return "SITE_URL пуст и ссылок на Диск нет: источник отключён."
    _page_down.clear()
    pat, out = date_pattern(day), [f"Ищу дату: {day:%d.%m.%Y}"]
    for page in all_site_urls():
        out += ["", f"Адрес: {page}"]
        try:
            final, html, links, folders = page_links(page)
        except Exception as e:  # noqa: BLE001
            out.append(f"❌ Не получилось открыть: {e!r}")
            continue
        drive = [(h, t) for h, t in links if DRIVE_FILE.search(h)]
        out += [f"Как открылась: {_last_route[0] or '—'}"] if html else []
        out += [f"Размер: {len(html)} символов, ссылок: {len(links)}, «.pdf» в коде: {html.lower().count('.pdf')}, "
                f"Google Диск: файлов {len(drive)}, папок {len(folders)}"]
        files = [(h, t) for h, t in links if re.search(r"pdf|file|download|drive\.google", h + t, re.I)]
        out.append(f"Похожие на файлы ({len(files)}), первые 8:")
        for h, t in files[:8]:
            m = DRIVE_FILE.search(h)
            real = f" [файл на Диске: {drive_title(m.group(1)) or '?'}]" if m else ""
            out.append(f"• {t[:40] or '(без текста)'} → {h[:70]}{real}")
        if not links:
            out += ["Ссылок нет совсем: список, возможно, подгружается скриптом.",
                    "Начало страницы: " + re.sub(r"\s+", " ", html[:300])]
    try:
        found = site_items(day)
        out += ["", f"Итог: подходящих файлов на {day:%d.%m}: {len(found)}"] + [f"→ {f['name']}" for f in found]
    except Exception as e:  # noqa: BLE001
        out += ["", f"Ошибка поиска: {e!r}"]
    return "\n".join(out)


async def site_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/site [дата] - что бот видит на сайте колледжа и на Google Диске (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    today = datetime.now(TZ).date()
    day, err = parse_day(" ".join(context.args or []), today)
    day = day or next_workday(today)
    try:
        text = await asyncio.to_thread(site_debug, day)
    except Exception as e:  # noqa: BLE001
        text = f"❌ Не получилось открыть сайт: {e!r}"
    await update.message.reply_text(text[:4000], reply_markup=KEYBOARD)


async def setfile_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/setfile ссылка - добавить ссылку на файл или папку Google Диска как источник замен (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    links = [a for a in (context.args or []) if DRIVE_FILE.search(a) or DRIVE_FOLDER.search(a)]
    if not links:
        cur = "\n".join(f"• {u}" for u in DATA["extra_urls"]) or "—"
        await update.message.reply_text(
            "Пришли ссылку на файл или папку Google Диска:\n/setfile https://drive.google.com/file/d/…/view\n\n"
            f"Сейчас добавлено:\n{cur}\n\nОчистить список: /clearfiles. Проверить, что бот видит: /site",
            reply_markup=KEYBOARD)
        return
    for u in links:
        if u in DATA["extra_urls"]:
            DATA["extra_urls"].remove(u)
        DATA["extra_urls"].append(u)
    del DATA["extra_urls"][:-10]  # храним последние 10
    _page_down.clear()
    save_data()
    lines = []
    for u in links:
        m = DRIVE_FILE.search(u)
        title = (await asyncio.to_thread(drive_title, m.group(1))) if m else ""
        lines.append(f"• {title or ('папка' if DRIVE_FOLDER.search(u) else 'имя файла не удалось узнать')}")
    await update.message.reply_text("✅ Добавил источник замен:\n" + "\n".join(lines)
                                    + "\n\nБот ищет в нём файл с датой в имени (например 14.10.2026.pdf). Проверка: /site",
                                    reply_markup=KEYBOARD)
    global _last_check
    _last_check = 0.0       # новый источник: проверяем замены сразу, не дожидаясь очередного круга таймера
    try:
        await watch_job(context)
    except Exception:  # noqa: BLE001
        log.exception("проверка замен после /setfile не удалась")


async def clearfiles_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/clearfiles - убрать ссылки на Google Диск, добавленные через /setfile (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    DATA["extra_urls"] = []
    save_data()
    await update.message.reply_text("🗑 Добавленные ссылки на Диск убраны.", reply_markup=KEYBOARD)


def site_find(day: date):
    for it in site_items(day):
        try:  # «подпись» версии файла, чтобы заметить, что файл перезалили (только заголовки, файл не качаем)
            with requests.get(it["site_url"], timeout=20, stream=True, headers=SITE_HEADERS) as h:
                it["modified"] = "|".join(h.headers.get(k, "") for k in ("ETag", "Last-Modified", "Content-Length"))
        except Exception:  # noqa: BLE001
            pass
        return it
    return None


def find_pdf(day: date):
    """Сначала Яндекс Диск, если там нет (или он недоступен) - сайт колледжа."""
    # Год в названии файла игнорируем (иногда пишут не тот год, например 2029): ищем только день и месяц.
    # Список идёт от новых файлов к старым, поэтому при совпадении берётся самый свежий.
    pat = re.compile(rf"(?<!\d)0?{day.day}\.0?{day.month}(?!\d)")
    disk_err = None
    try:
        for it in list_items():
            name = it["name"].lower()
            if name.endswith(".pdf") and pat.search(name):
                return it
    except Exception as e:  # noqa: BLE001
        disk_err = e
        log.warning("Яндекс Диск недоступен: %r", e)
    try:
        it = site_find(day)
    except Exception:  # noqa: BLE001
        log.exception("не удалось проверить сайт колледжа")
        if disk_err:
            raise disk_err
        return None
    if it:
        log.info("замены на %s найдены на сайте: %s", day, it["site_url"])
    return it


def download(item) -> bytes:
    if item.get("site_url"):
        r = requests.get(item["site_url"], timeout=60, headers=SITE_HEADERS)
        r.raise_for_status()
        if not r.content.lstrip()[:5].startswith(b"%PDF"):
            raise ValueError("По ссылке с сайта пришёл не PDF: " + item["site_url"])
        return r.content
    url = item.get("file")
    if not url:
        params = {"public_key": DISK_URL}
        if item.get("path"):
            params["path"] = item["path"]
        r = requests.get(API + "/download", params=params, timeout=30)
        r.raise_for_status()
        url = r.json()["href"]
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.content


# ---------- Разбор PDF ----------
# Таблица в PDF набрана текстом, колонки разделены символами "|":
# | группа | пара | предмет (зам.) | ауд | препод. (зам.) | предмет (расп.) | ауд | препод. (расп.) |

KEYS = ("ns", "na", "nt", "os", "oa", "ot")  # новый предмет/ауд/препод, старый предмет/ауд/препод


def group_lines(words, tol=2):
    lines = []
    for w in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(w["top"] - lines[-1][0]) <= tol:
            lines[-1][1].append(w)
        else:
            lines.append([w["top"], [w]])
    return [(t, sorted(ws, key=lambda w: w["x0"])) for t, ws in lines]


def page_lines(page):
    # y_tolerance мал специально: строки таблицы идут через ~5 pt, а текст боковой панели стоит между ними.
    # При стандартных 3 pt pdfplumber склеивал их в одну «строку», блок группы ломался и бот писал «По расписанию».
    words = page.extract_words(x_tolerance=1.5, y_tolerance=0.5)
    return [" ".join(w["text"] for w in ws) for _, ws in group_lines(words)]


BARS = re.compile("[│┃║╎╏┆┇┊┋¦∣｜ǀ⏐]")  # похожие на "|" символы (в т.ч. псевдографика)


def split_rows(lines):
    """Строки таблицы (по 8 ячеек) и текст справа от таблицы (боковая панель)."""
    rows, tails = [], []
    for ln in lines:
        ln = BARS.sub("|", ln)
        if "|" not in ln:
            tails.append(ln.strip())
            continue
        head, _, tail = ln.rpartition("|")
        if tail.strip():
            tails.append(tail.strip())
        cells = [c.strip() for c in head.split("|")]
        if cells and cells[0] == "":
            cells = cells[1:]
        rows.append(cells)
    return [r for r in rows if len(r) == 8], tails


def uniq(seq):
    out = []
    for x in seq:
        if x and x not in out and x not in SKIP:
            out.append(x)
    return out


def collect_group(rows, code):
    """Собирает пары нужной группы. Возвращает (пары, строки для отладки, все группы)."""
    cur, lesson, lessons, raw, groups = None, None, {}, [], []
    for c in rows:
        if c[0]:
            cur = c[0] if c[0].isdigit() else None
            lesson = None
            if cur and cur not in groups:
                groups.append(cur)
        if cur != code:
            continue
        if c[1].isdigit():
            lesson = int(c[1])
        if lesson is None:
            continue
        d = lessons.setdefault(lesson, {k: [] for k in KEYS})
        for key, val in zip(KEYS, c[2:8]):
            if val:
                d[key].append(val)
        raw.append(" | ".join(c[1:]))
    return lessons, raw, groups


def room_str(r):
    """«каб. 205», а для спортзала и т.п. (не номер) - просто «спортзал»."""
    r = str(r).strip()
    return f"каб. {r}" if r[:1].isdigit() else r


def room_html(r):
    """То же, но с жирным номером (HTML)."""
    r = str(r).strip()
    return f"каб. <b>{esc_html(r)}</b>" if r[:1].isdigit() else f"<b>{esc_html(r)}</b>"


def fmt(subj, teach, aud):
    """Пара одной строкой: «Предмет (Препод, каб. 205)». Если кабинет не указан, он не пишется."""
    s = " / ".join(uniq(subj))
    extra = uniq(teach) + [room_str(a) for a in uniq(aud)]
    if extra:
        s = f"{s} ({', '.join(extra)})" if s else ", ".join(extra)
    return s


# ---------- Кабинеты преподавателей из боковой панели (только для замен) ----------
# Справа от таблицы в PDF написано примерно так: "Иванов И.И. (1-4, 6) 205".
# Из этого берём: фамилия -> какие уроки -> какой кабинет.

_NAME = r"[А-ЯЁ][А-Яа-яЁё\-]+"
ENTRY = re.compile(rf"({_NAME})((?:\s+[А-ЯЁ]\.\s?(?:[А-ЯЁ]\.)?)?)\s*\(([^()]*\d[^()]*)\)")
ROOM_AFTER = re.compile(
    r"^[\s:;,–—\-=]*(?:(?:ауд|каб|кабинет|к)\b\.?\s*)?"
    r"(\d[\w\-/]*|спорт\.?\s?зал\w*|акт\.?\s?зал\w*|[а-яё]*зал\w*)", re.I)
ROOM_ANY = re.compile(r"(?:^|[\s:;,(])(?:(?:ауд|каб|кабинет|к)\b\.?\s*)?(\d[\w\-/]*)", re.I)


def parse_lesson_set(s):
    """'1,2,3,5-8' -> {1,2,3,5,6,7,8} (тире любого вида)."""
    nums = set()
    for a, b in re.findall(r"(\d+)\s*[-–—]\s*(\d+)", s):
        if int(a) <= int(b) <= 12:
            nums.update(range(int(a), int(b) + 1))
    rest = re.sub(r"\d+\s*[-–—]\s*\d+", " ", s)
    nums.update(int(x) for x in re.findall(r"\d+", rest) if int(x) <= 12)
    return nums


def _norm(s):
    return s.lower().replace("ё", "е")


BOX_CHARS = re.compile("[─━│┃┌┍┎┏┐┑┒┓└┕┖┗┘┙┚┛├┝┞┟┠┡┢┣┤┥┦┧┨┩┪┫┬┭┮┯┰┱┲┳┴┵┶┷┸┹┺┻┼┽┾┿╀╁╂╃╄╅╆╇╈╉╊╋═║╔╗╚╝╠╣╦╩╬_]+")
ROOM_TOK = (r"(?:(?:ауд|каб|кабинет|к)\b\.?\s*)?"
            r"(\d[\w\-/]*|спорт\.?\s?зал\w*|акт\.?\s?зал\w*|[а-яё]*зал\w*|конф[\-\s]?з\w*|библ\w*\.?)")
_INIT = r"((?:\s+[А-ЯЁ]\.\s?(?:[А-ЯЁ]\.)?)?)"
# формат 1: «Горбова Г.И. 402 (3-6)»: кабинет ПЕРЕД скобками с уроками
NAME_ROOM = re.compile(rf"({_NAME}){_INIT}\s+{ROOM_TOK}\s*\(([^()]*)\)", re.I)
# продолжение: «307 (7-8)» без фамилии - тот же преподаватель, другой кабинет на других уроках
ROOM_ONLY = re.compile(rf"(?<![\w.]){ROOM_TOK}\s*\(([^()]*)\)", re.I)
NAME_ONLY = re.compile(rf"^\s*({_NAME}){_INIT}\s*$")


def _lesson_set(s):
    """Номера уроков из скобок; «общ»/«все» (без цифр) - все уроки дня."""
    nums = parse_lesson_set(s)
    if not nums and re.search(r"общ|все", s, re.I):
        nums = set(range(1, 13))
    return nums


def _room_text(r):
    return re.sub(r"\s+", " ", r.strip())


def _disp(name, init):
    """«Царикевич» + « М.И.» -> «Царикевич М.И.»."""
    return (name + " " + re.sub(r"\s+", "", init or "")).strip() if init and init.strip() else name


def parse_rooms(tails):
    """Список записей [{'name', 'init', 'disp', 'lessons', 'room'}] из текста справа от таблицы.
    Понимает оба вида записи: «Горбова Г.И. 402 (3-6)» и «Иванов И.И. (1-4, 6) 205»."""
    out = []
    last = None  # (фамилия, инициалы, как показывать) для строк-продолжений вида «307 (7-8)»

    def set_last(name, init):
        nonlocal last
        last = (_norm(name), re.sub(r"[^а-яё]", "", _norm(init or "")), _disp(name, init))

    def add(lessons, room):
        if last and lessons and room:
            out.append({"name": last[0], "init": last[1], "disp": last[2],
                        "lessons": lessons, "room": _room_text(room)})

    for ln in tails:
        # линии границ таблицы («├────┼──┤», бывают между строками панели) - не текст: убираем, пустая строка не сбрасывает фамилию
        ln = BOX_CHARS.sub(" ", ln).strip()
        if not ln:
            continue
        n_before = len(out)
        found = list(NAME_ROOM.finditer(ln))
        for m in found:
            set_last(m.group(1), m.group(2))
            add(_lesson_set(m.group(4)), m.group(3))
            # остаток строки после первой записи: «... 307 (7-8)» - ещё кабинеты того же преподавателя
            for m2 in ROOM_ONLY.finditer(ln, m.end()):
                if any(f.start() <= m2.start() < f.end() for f in found):
                    continue
                add(_lesson_set(m2.group(2)), m2.group(1))
        if found:
            continue
        mo = NAME_ONLY.match(ln)
        if mo:  # строка только с фамилией: кабинеты будут на следующей строке
            set_last(mo.group(1), mo.group(2))
            continue
        cont = list(ROOM_ONLY.finditer(ln)) if last and not ENTRY.search(ln) else []
        for m2 in cont:
            add(_lesson_set(m2.group(2)), m2.group(1))
        if cont:
            continue
        # формат 2 (старый): «Иванов И.И. (1-4, 6) 205»
        prev_end = 0
        found2 = list(ENTRY.finditer(ln))
        for m in found2:
            lessons = parse_lesson_set(m.group(3))
            rm = ROOM_AFTER.match(ln[m.end():])
            room = rm.group(1).strip() if rm else None
            if room is None and len(found2) == 1:  # кабинет мог стоять перед фамилией
                before = ROOM_ANY.findall(ln[prev_end:m.start()])
                room = before[-1] if before else None
            prev_end = m.end()
            set_last(m.group(1), m.group(2))
            add(parse_lesson_set(m.group(3)), room)
        if not found2 and len(out) == n_before:
            last = None  # посторонняя строка: продолжение больше не относится к прошлой фамилии
    return out


def subject_room(plan, num, rooms):
    """(преподаватель, кабинет) для пары по расписанию: фамилия из TEACHERS, кабинет из боковой панели.
    None - нет преподавателя в базе или нет кабинета в файле."""
    surname = TEACHER_OF.get(_subj_key(plan))
    if not surname:
        place = SUBJECT_ROOMS.get(_subj_key(plan))
        return ("", place) if place else None
    sn = _norm(surname)
    for r in rooms or []:
        if r["name"] == sn and num in r["lessons"]:
            return r["disp"], r["room"]
    if sn in DEFAULT_ROOMS:  # преподавателя нет в файле замен - постоянный кабинет
        return surname, DEFAULT_ROOMS[sn]
    return None


def room_by_subject(plan, num, rooms):
    """Пара по расписанию: «Фамилия И.О., каб. N» или None."""
    r = subject_room(plan, num, rooms)
    if not r:
        return None
    return f"{r[0]}, {room_str(r[1])}" if r[0] else room_str(r[1])


def find_room(teacher, num, rooms):
    """Кабинет преподавателя на данном уроке (или None)."""
    parts = teacher.split(None, 1)
    if not parts:
        return None
    name = _norm(parts[0])
    init = re.sub(r"[^а-яё]", "", _norm(parts[1])) if len(parts) > 1 else ""
    for r in rooms:
        if r["name"] != name or num not in r["lessons"]:
            continue
        if init and r["init"] and not (init.startswith(r["init"]) or r["init"].startswith(init)):
            continue  # однофамильцы с другими инициалами
        return r["room"]
    return DEFAULT_ROOMS.get(name)  # в файле замен кабинета нет - постоянный кабинет преподавателя, если он известен


def fmt_new(d, num, rooms):
    """Как fmt для новой пары, но с кабинетом из боковой панели, если в таблице он не указан."""
    teach, auds = uniq(d["nt"]), uniq(d["na"])
    if auds:
        return fmt(d["ns"], d["nt"], d["na"])
    found = {t: find_room(t, num, rooms) for t in teach}
    if not any(found.values()):
        return fmt(d["ns"], d["nt"], d["na"])
    if len(teach) == 1:
        extra = [f"{teach[0]}, {room_str(found[teach[0]])}"]
    else:
        extra = ["; ".join(f"{t} — {room_str(found[t])}" if found[t] else t for t in teach)]
    s = " / ".join(uniq(d["ns"]))
    return f"{s} ({', '.join(extra)})"


CANCEL_MARK = "урока не будет"  # по этой фразе build_message понимает, что в замене есть снятый урок


def when_phrase(day) -> str:
    """'завтра' / 'сегодня' / 'в пятницу (09.10)' - как сказать про день замены."""
    if day is None:
        return "в этот день"
    delta = (day - datetime.now(TZ).date()).days
    if delta == 0:
        return "сегодня"
    if delta == 1:
        return "завтра"
    acc = ["в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу", "в воскресенье"]
    return f"{acc[day.weekday()]} ({day:%d.%m})"


def lessons_to_lines(lessons, rooms=None, day=None, compare=True):
    """Шаблон: «• Уроки 1–2: завтра вместо <было> будет <стало>». В скобках - препод и кабинет
    (кабинета нет в файле - не пишем). Одна и та же функция работает для кнопки «Замены» и для рассылки."""
    when = when_phrase(day)
    rows = []
    for num in sorted(lessons):
        d = lessons[num]
        old = fmt(d["os"], d["ot"], d["oa"])
        new = fmt(d["ns"], d["nt"], d["na"])
        if old == new:
            continue  # по факту ничего не изменилось
        new = fmt_new(d, num, rooms)  # то же, но с кабинетом из боковой панели
        if rows and rows[-1][1] == (old, new) and rows[-1][0][-1] == num - 1:
            rows[-1][0].append(num)
        else:
            rows.append(([num], (old, new)))
    out = []
    for nums, (old, new) in rows:
        label = f"Урок {nums[0]}" if len(nums) == 1 else f"Уроки {nums[0]}–{nums[-1]}"
        if new.lower().startswith("урок снят"):
            was = f" вместо {old}" if old and compare else ""
            out.append(f"• {label}: {when}{was} {CANCEL_MARK}")
        elif not old:
            out.append(f"• {label}: {when} дополнительно будет {new}")
        elif not new:
            out.append(f"• {label}: {when}{f' вместо {old}' if compare else ''} {CANCEL_MARK}")
        else:
            out.append(f"• {label}: {when}{f' вместо {old}' if compare else ''} будет {new}")
    return out


def info_hour(lines):
    start = next((i for i, l in enumerate(lines) if "нформационн" in l), None)
    if start is None:
        return None
    seg = ""
    for l in lines[start + 1:]:
        if "у остальных" in l.lower():
            break
        m = re.match(rf"^\s*{re.escape(GROUP_NAME)}\s+(.+?)\s*$", l) if not seg else None
        if m:  # формат «01-24 ТЭПА 218» -> «ТЭПА, каб. 218»
            what = m.group(1)
            m2 = re.match(r"^(.+?)\s+(\d+\w*)$", what)
            return f"{m2.group(1)}, каб. {m2.group(2)}" if m2 else what
        seg = (seg + " " + l).strip()
        if not seg.endswith((",", "-", "–")):
            parts = re.split(r"\s[-–—]\s", seg)
            if GROUP_NAME in " - ".join(parts[:-1]):
                return parts[-1].strip()
            seg = ""
    return None


def analyze(pdf_bytes: bytes, day: date = None, compare: bool = True):
    """Возвращает (строки замен | None, инфо-час | None, текст для отладки)."""
    changes, info, debug = None, None, []
    group_lessons, rooms, side_raw = None, [], []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for n, page in enumerate(pdf.pages, 1):
            lines = page_lines(page)
            if not lines:
                raise ValueError("В PDF нет текста (похоже, это скан).")
            rows, tails = split_rows(lines)
            if not rows:
                odd = sorted({c for l in lines[:15] for c in l if not c.isalnum() and c not in " .,-()/"})
                codes = " ".join(f"{c}=U+{ord(c):04X}" for c in odd[:15])
                raise ValueError("Не нашёл строки таблицы. Символы: " + codes
                                 + ". Начало файла: " + " // ".join(lines[:6]))
            lessons, raw, groups = collect_group(rows, GROUP_CODE)
            debug.append(f"Стр. {n}: строк {len(lines)}, в таблице {len(rows)}, группы: " + ", ".join(groups))
            info = info or info_hour(tails)
            rooms += parse_rooms(tails)
            side_raw += [t for t in tails if "(" in t]
            if raw and group_lessons is None:
                group_lessons = lessons
                debug.append(f"Блок {GROUP_CODE}:\n" + "\n".join(raw))
    if group_lessons is not None:
        changes = lessons_to_lines(group_lessons, rooms, day, compare)
    if changes is None:
        debug.append(f"Группа {GROUP_CODE} в таблице не найдена.")
    debug.append(f"Информационный час: {info or 'нет'}")
    debug.append("Боковая панель (строки со скобками):\n" + ("\n".join(side_raw) or "—"))
    debug.append("Кабинеты, которые бот распознал:\n" + (
        "\n".join(f"{r['name']} {r['init']} уроки {sorted(r['lessons'])} → {r['room']}" for r in rooms) or "—"))
    return changes, info, "\n".join(debug)


# ---------- Бан (управляет админ) ----------

def is_banned(uid: int) -> bool:
    ban = DATA["banned"].get(str(uid))
    if not ban:
        return False
    until = ban.get("until", 0)
    if until and datetime.now().timestamp() >= until:  # срок бана вышел
        del DATA["banned"][str(uid)]
        save_data()
        return False
    return True


def parse_duration(text: str):
    """'30m' / '12h' / '7d' (можно и м/ч/д) -> секунды, иначе None."""
    m = re.fullmatch(r"(\d+)\s*([mhdмчд])", text.strip().lower())
    if not m:
        return None
    return int(m.group(1)) * {"m": 60, "м": 60, "h": 3600, "ч": 3600, "d": 86400, "д": 86400}[m.group(2)]


def ban_label(uid: str, ban: dict) -> str:
    name = ban.get("name") or DATA["stats"]["users"].get(uid, {}).get("name") or "без имени"
    until = ban.get("until", 0)
    end = f"до {datetime.fromtimestamp(until, TZ):%d.%m %H:%M}" if until else "навсегда"
    why = ", антиспам" if ban.get("reason") == "spam" else ""
    return f"{uid} — {name} ({end}{why})"


# ---------- Ключи доступа ----------
# Ключ даёт доступ навсегда (dur = 0) или на время (dur = секунд с момента ввода ключа).
# Админы (ADMIN_IDS) проходят без ключа. Пока проверка выключена (/access off), бот открыт для всех.

KEY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # без похожих символов (0/O, 1/I)
WARN_MAX = 24 * 3600                               # предупреждать о конце доступа не раньше чем за сутки
ADMIN_CONTACT = os.environ.get("ADMIN_CONTACT", "").strip()  # например @username - покажем тем, у кого нет ключа


def norm_key(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def fmt_key(key: str) -> str:
    return f"{key[:4]}-{key[4:]}"


def dur_label(secs: int) -> str:
    if not secs:
        return "навсегда"
    if secs % 86400 == 0:
        return f"{secs // 86400} дн."
    if secs >= 3600:
        return f"{secs // 3600} ч"
    return f"{max(1, secs // 60)} мин"


def until_label(until: float) -> str:
    return "навсегда" if not until else f"до {datetime.fromtimestamp(until, TZ):%d.%m.%Y %H:%M}"


def parse_term(text: str):
    """'7d' / '12h' / '30m' -> секунды; 'навсегда' / '0' -> 0; непонятное -> None."""
    t = text.strip().lower()
    if t in ("0", "forever", "навсегда", "inf", "∞"):
        return 0
    return parse_duration(t)


def grant(uid: int, dur: int):
    """Выдаёт доступ на dur секунд (0 = навсегда). Если доступ уже есть - продлевает."""
    allowed, now = DATA["access"]["allowed"], time.time()
    cur = allowed.get(str(uid))
    live = bool(cur) and (not cur["until"] or cur["until"] > now)
    if not dur or (live and not cur["until"]):
        until = 0
    else:
        until = (cur["until"] if live else now) + dur
    allowed[str(uid)] = {"until": until, "granted": now, "warned": False}


def has_access(uid: int) -> bool:
    """Доступ к заменам и остальным функциям бота. Играм он не нужен."""
    if str(uid) in DATA["nozam"] and uid not in ADMIN_IDS:
        return False
    acc = DATA["access"]
    if not acc["required"] or uid in ADMIN_IDS:
        return True
    a = acc["allowed"].get(str(uid))
    return bool(a) and (not a["until"] or time.time() < a["until"])


def has_dz_access(uid: int) -> bool:
    """Доступ к дифзачету: админы всегда, остальные только после ввода ключа дифзачета."""
    if uid in ADMIN_IDS or DATA["dz_open"]:
        return True
    a = DATA["dz"].get(str(uid))
    return bool(a) and (not a["until"] or time.time() < a["until"])


def grant_dz(uid: int, dur: int):
    """Выдаёт доступ к дифзачету на dur секунд (0 = навсегда), действующий доступ продлевает."""
    cur, now = DATA["dz"].get(str(uid)), time.time()
    live = bool(cur) and (not cur["until"] or cur["until"] > now)
    until = 0 if not dur or (live and not cur["until"]) else (cur["until"] if live else now) + dur
    DATA["dz"][str(uid)] = {"until": until, "granted": now}


def known_users() -> list:
    """Все, кто хоть раз пользовался ботом (личные чаты), кроме админов."""
    ids = {int(u) for u in DATA["stats"]["users"] if u.lstrip("-").isdigit()}
    ids |= set(DATA["subs"])
    ids |= {int(k) for k in DATA["prefs"] if k.lstrip("-").isdigit()}
    return sorted(i for i in ids if i > 0 and i not in ADMIN_IDS)


def grant_targets():
    """(кому выдать, у кого доступ уже действует, заблокированные)."""
    allowed, now = DATA["access"]["allowed"], time.time()
    todo, already, banned = [], [], []
    for uid in known_users():
        a = allowed.get(str(uid))
        if is_banned(uid):
            banned.append(uid)
        elif a and (not a["until"] or a["until"] > now):
            already.append(uid)
        else:
            todo.append(uid)
    return todo, already, banned


def grant_all(dur: int):
    """Сразу выдаёт и активирует доступ всем, кто пользовался ботом и ещё не имеет его. Ключи не нужны."""
    todo, already, banned = grant_targets()
    for uid in todo:
        grant(uid, dur)
    save_data()
    return todo, already, banned


def key_state(k: dict) -> str:
    return "used" if k["uses"] >= k["max_uses"] else "ok"


def redeem_key(uid: int, raw: str, kind: str = "access") -> str:
    """Применяет ключ нужного типа. Возвращает 'ok' / 'invalid' / 'used'."""
    k = DATA["access"]["keys"].get(norm_key(raw))
    if not k or k.get("kind", "access") != kind:
        return "invalid"
    if key_state(k) == "used":
        return "used"
    k["uses"] += 1
    k["users"].append(uid)
    if kind == "dz":
        grant_dz(uid, k["dur"])
    elif kind == "unban":
        DATA["banned"].pop(str(uid), None)
        _muted_until.pop(uid, None)
        _strikes.pop(uid, None)
    else:
        grant(uid, k["dur"])
    save_data()
    return "ok"


def create_key(uses: int, dur: int, kind: str = "access") -> str:
    keys = DATA["access"]["keys"]
    while True:
        key = "".join(secrets.choice(KEY_ALPHABET) for _ in range(8))
        if key not in keys:
            break
    keys[key] = {"created": time.time(), "dur": dur, "max_uses": uses, "uses": 0, "users": [], "kind": kind}
    save_data()
    return key


def set_access(on: bool, strict: bool = False) -> str:
    """Включает/выключает проверку ключа, возвращает текст для админа."""
    acc = DATA["access"]
    if not on:
        acc["required"] = False
        save_data()
        return "🔓 Проверка ключа выключена: бот открыт для всех."
    if strict:
        n = len(acc["allowed"])
        acc["allowed"] = {}
        text = f"🔒 Проверка ключа включена. Доступ сброшен и у тех, кто вводил ключ ({n}): ключ нужен каждому, кроме админов."
    else:
        # доступ сохраняется только у тех, кто вводил ключ (и у админов); остальным ключ нужен
        known = set(DATA["subs"]) | {int(u) for u in DATA["stats"]["users"] if u.lstrip("-").isdigit()}
        without = [u for u in known if u not in ADMIN_IDS and str(u) not in acc["allowed"]]
        text = (f"🔒 Проверка ключа включена. У кого уже есть ключ ({len(acc['allowed'])}) и у админов доступ остаётся. "
                f"Без ключа остались {len(without)} чел., кто раньше пользовался ботом: им нужен ключ.\n"
                "Выдать им доступ сразу, без ключей: /grantall навсегда (или /grantall 30d).")
    acc["required"] = True
    save_data()
    return text


KEY_ERRORS = {
    "invalid": "❌ Неверный ключ. Проверь и отправь ещё раз.",
    "used": "❌ Этот ключ уже использован. Попроси новый у администратора.",
    "forever": "✅ У тебя уже доступ навсегда, ключ тратить не нужно. Он остаётся действующим.",
    "locked": "⏳ Слишком много неверных ключей. Подожди 15 минут и попробуй снова.",
}
FAIL_LIMIT, FAIL_WINDOW, FAIL_LOCK = 5, 600, 900   # 5 неверных ключей за 10 минут -> пауза 15 минут
_key_fails = {}                                    # user_id -> [число ошибок, начало окна, пауза до]


def try_key(uid: int, raw: str, kind: str = "access") -> str:
    """Применяет ключ с защитой от перебора. Возвращает 'ok' / 'invalid' / 'used' / 'forever' / 'locked'."""
    now = time.time()
    f = _key_fails.get(uid)
    if f and f[2] > now:
        return "locked"
    a = DATA["access"]["allowed"].get(str(uid))
    k0 = DATA["access"]["keys"].get(norm_key(raw))
    if kind == "access" and a and not a["until"] and k0 and k0.get("kind", "access") == "access":
        return "forever"  # доступ уже вечный: ключ не расходуем
    d = DATA["dz"].get(str(uid))
    if kind == "dz" and d and not d["until"] and k0 and k0.get("kind") == "dz":
        return "forever"
    res = redeem_key(uid, raw, kind)
    if res == "invalid":
        if not f or now - f[1] > FAIL_WINDOW:
            f = [0, now, 0]
        f[0] += 1
        if f[0] >= FAIL_LIMIT:
            f = [0, now, now + FAIL_LOCK]
        _key_fails[uid] = f
    elif res == "ok":
        _key_fails.pop(uid, None)
    return res


def lock_text(note: str = "") -> str:
    who = f"Ключ выдаёт администратор: {ADMIN_CONTACT}" if ADMIN_CONTACT else "Ключ выдаёт администратор."
    return f"{note}🔒 Доступ к боту по ключу.\n\nОтправь ключ сообщением (вид XXXX-XXXX).\n{who}"


def games_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup([[GAMES_BUTTON]], resize_keyboard=True)


def is_games_update(update: Update) -> bool:
    """Всё, что относится к играм: кнопка «🎮 Игры», игровые команды, приглашения в партию."""
    if update.callback_query:
        return update.callback_query.data == "menu:x"
    text = (update.message.text or "").strip() if update.message else ""
    return bool(re.match(r"(?i)^(/(games|chess|checkers|pvz|myid)(@\w+)?\b|\W*игры\W*$|/start(@\w+)?\s+chess_[0-9a-f]{8}$)", text))


async def nozam_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/zamoff <id> - отключить замены, /zamon <id> - вернуть, /zamlist - список (только админ)."""
    if update.effective_user.id not in ADMIN_IDS:
        return
    cmd, args = update.message.text.split()[0].split("@")[0].lower(), context.args
    if cmd == "/zamlist":
        await update.message.reply_text("Без доступа к заменам:\n" + ("\n".join(DATA["nozam"]) or "никого"))
        return
    if len(args) != 1 or not args[0].isdigit():
        await update.message.reply_text(f"Напиши так: {cmd} 123456789 (id человек узнаёт командой /myid)")
        return
    uid = int(args[0])
    if uid in ADMIN_IDS:
        await update.message.reply_text("У админа доступ отключить нельзя.")
        return
    if cmd == "/zamoff":
        DATA["nozam"][str(uid)] = time.time()
        note, kb = "🔒 Тебе отключили доступ к заменам. Игры по-прежнему доступны.", games_keyboard()
        done = f"Готово: у {uid} больше нет доступа к заменам."
    else:
        if DATA["nozam"].pop(str(uid), None) is None:
            await update.message.reply_text("У этого человека замены и не отключались.")
            return
        DATA["kb"].pop(str(uid), None)      # вернём полные кнопки
        note, kb = "✅ Доступ к заменам вернули. Напиши /start.", None
        done = f"Готово: {uid} снова может смотреть замены."
    save_data()
    await _safe_send(context.bot, uid, note, kb)
    await update.message.reply_text(done)


# ---------- Дифзачет: тест по отдельному ключу ----------

DZ_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dz_test.html")
DZ_NOTE = ("📝 Дифзачет по УиСПИ.\n\n"
           "⚠️ Это примерный дифзачет, а не точный: ответы на настоящем могут отличаться. "
           "Правильность не гарантируется.")
DZ_ERROR = ("❌ Ошибка 513\n\nНет ключа доступа к дифзачету. "
            "Отправь ключ сообщением (вид XXXX-XXXX).")
_dz_wait = {}  # user_id -> до какого времени ждём ключ после нажатия кнопки


async def try_dz_key(msg, uid: int) -> bool:
    """Если прислали ключ дифзачета (или неверный ключ сразу после ошибки 513), обрабатывает его."""
    raw = (msg.text or "").strip() if msg else ""
    m = re.match(r"(?i)^/start(?:@\w+)?\s+(\S+)$", raw)  # ссылка t.me/бот?start=КЛЮЧ
    if m:
        raw = m.group(1)
    if not re.fullmatch(r"[A-Za-z0-9]{4}[- ]?[A-Za-z0-9]{4}", raw):
        return False
    k = DATA["access"]["keys"].get(norm_key(raw))
    if k:
        if k.get("kind") != "dz":
            return False
    elif _dz_wait.get(uid, 0) < time.time():
        return False
    res = try_key(uid, raw, "dz")
    if res == "ok":
        _dz_wait.pop(uid, None)
        await msg.reply_text(f"✅ Ключ принят! Дифзачет открыт: {until_label(DATA['dz'][str(uid)]['until'])}.\n"
                             f"Нажми «{DZ_BUTTON}».", reply_markup=KEYBOARD)
    else:
        await msg.reply_text(KEY_ERRORS[res])
    return True


# При закрытом дифзачете люди без ключа получают тест с окном-предупреждением через каждые 1-5 ответов
DZ_ADS = r"""<style>
#ad{position:fixed;inset:0;z-index:99;background:#000c;display:flex;align-items:center;justify-content:center;padding:16px}
#adbox{position:relative;width:100%;max-width:340px;height:360px;overflow:hidden;background:#fffbe6;color:#222;border:4px dashed #e11d48;border-radius:18px;text-align:center;padding:64px 18px}
#adbox h3{margin:0 0 12px;font-size:26px;color:#e11d48}#adbox p{margin:0;font-size:17px}
#adbox button{border:0;font-weight:800;cursor:pointer}
#adx{position:absolute;top:10px;right:10px;width:42px;height:42px;border-radius:50%;background:#222;color:#fff;font-size:22px}
.adrow{display:flex;gap:12px;justify-content:center;margin-top:28px}.adrow button{padding:14px 30px;border-radius:12px;background:#222;color:#fff;font-size:18px}
</style>
<script>
(()=>{
let ov=null;
function win(title,text,extra){
 if(!ov){ov=document.createElement('div');ov.id='ad';ov.onclick=e=>e.stopPropagation();document.body.appendChild(ov)}
 ov.innerHTML='<div id="adbox"><h3>'+title+'</h3><p>'+text+'</p>'+(extra||'')+'</div>';
 return ov.firstChild}
// предупреждение: крестик появляется через 3 секунды, иначе окно не закрыть
function warn(){
 const box=win('⚠️ Внимание','Это примерный дифзачет: ответы и формулировки на настоящем могут отличаться.<br><br><b>Правильность не гарантируется.</b>');
 setTimeout(()=>{
  const x=document.createElement('button');x.id='adx';x.textContent='✕';x.setAttribute('aria-label','Закрыть');
  x.onclick=()=>{ov.remove();ov=null};box.appendChild(x)},3000)}
// через случайные 1-5 ответов
const answer=check,gap=()=>1+(Math.random()*5|0);let left=gap();
check=function(){answer();if(--left<=0){left=gap();warn()}};
// без ключа: разделы с ответами закрыты, а после теста нет ни итогов, ни работы над ошибками
document.addEventListener('click',e=>{if(!e.target.closest('#keys,#qa'))return;e.stopImmediatePropagation();e.preventDefault();
 const box=win('❌ Ошибка 513','Этот раздел доступен только по ключу.','<div class="adrow"><button id="adclose">Понятно</button></div>');
 box.querySelector('#adclose').onclick=()=>{ov.remove();ov=null}},true);
finish=function(){
 document.getElementById('final').innerHTML='<h2>Тест завершён</h2><p>Итоги и разбор ошибок доступны только по ключу.</p><div class="acts"><button class="btn pri" id="home2">В меню</button></div>';
 show('final')};
document.addEventListener('keydown',e=>{if(ov){e.stopImmediatePropagation();e.preventDefault()}},true);
})();
</script>
"""


def dz_ads_page() -> str:
    with open(DZ_FILE, encoding="utf-8") as f:
        head, tag, tail = f.read().rpartition("</body>")
    return head + DZ_ADS + tag + tail


def dz_url() -> str:
    ext = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    return ext + "/dz" if ext and not CHESS_IMPORT_ERROR else ""


async def dz_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Кнопка «📝 Дифзачет» или /dz."""
    uid, msg = update.effective_user.id, update.message
    AWAIT_TIME.pop(update.effective_chat.id, None)
    if not os.path.isfile(DZ_FILE):
        await msg.reply_text("Файл теста не найден на сервере (dz_test.html).", reply_markup=KEYBOARD)
        return
    if dz_url():
        await msg.reply_text(f"{DZ_NOTE}\n\nНажми кнопку ниже, чтобы открыть.", reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("📝 Открыть тест", web_app=WebAppInfo(url=dz_url()))]]))
    else:  # веб-сервера нет: отдаём файлом без права пересылки
        if has_dz_access(uid):
            with open(DZ_FILE, "rb") as f:
                data = f.read()
        else:
            data = dz_ads_page().encode("utf-8")
        await msg.reply_document(data, filename="dz_test.html", protect_content=True,
                                 caption=f"{DZ_NOTE}\n\nОткрой файл в браузере.")


# Пустая страница-загрузчик: сам тест сервер отдаёт только после проверки подписи Telegram и ключа
DZ_LOADER = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Дифзачет</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script></head>
<body style="font:18px system-ui;text-align:center;padding:40px 20px;background:#fff;color:#222">
<p id="s">Загрузка…</p><script>
const tg = window.Telegram.WebApp; tg.ready(); tg.expand();
fetch("/api/dz", {method: "POST", body: tg.initData})
  .then(async r => { const t = await r.text(); if (!r.ok) throw new Error(t);
                     document.open(); document.write(t); document.close(); })
  .catch(e => { document.getElementById("s").textContent = e.message; });
</script></body></html>"""


def register_dz(web_app):
    async def loader(request):
        return aio_web.Response(text=DZ_LOADER, content_type="text/html")

    async def content(request):
        user = chess_web.validate_init_data(await request.text(), BOT_TOKEN)
        if not user:
            return aio_web.Response(status=401, text="Открой дифзачет кнопкой в боте.")
        uid = int(user["id"])
        if is_banned(uid) or not has_access(uid):
            return aio_web.Response(status=403, text="Ошибка 513: нет доступа к дифзачету.")
        if not has_dz_access(uid):
            return aio_web.Response(text=dz_ads_page(), content_type="text/html",
                                    headers={"Cache-Control": "no-store"})
        return aio_web.FileResponse(DZ_FILE, headers={"Cache-Control": "no-store"})

    web_app.router.add_get("/dz", loader)
    web_app.router.add_post("/api/dz", content)


async def dzkey_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/dzkey [срок] [кол-во] - ключи дифзачета (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = context.args or []
    dur = parse_term(args[0]) if args else 0
    count = args[1] if len(args) > 1 else "1"
    if dur is None or not count.isdigit() or not 1 <= int(count) <= 30:
        await update.message.reply_text("Формат: /dzkey [срок] [кол-во от 1 до 30]. Примеры: /dzkey, /dzkey 7d, /dzkey 0 10")
        return
    keys = [create_key(1, dur, "dz") for _ in range(int(count))]
    await update.message.reply_text(
        f"📝 Ключи дифзачета: {count}, доступ: {dur_label(dur)}. Каждый одноразовый.\n\n"
        + "\n".join(f"`{fmt_key(k)}`" for k in keys), parse_mode="Markdown")


def set_dz_open(on: bool) -> str:
    DATA["dz_open"] = on
    save_data()
    return ("🔓 Дифзачет открыт для всех: ключ не нужен. Закрыть: /dzopen off" if on else
            "🔒 Дифзачет снова по ключу. У кого ключ уже введён, доступ сохранился.")


async def dzopen_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/dzopen on|off - открыть дифзачет без ключей или снова закрыть (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = [a.lower() for a in (context.args or [])]
    if not args or args[0] not in ("on", "off", "вкл", "выкл"):
        await update.message.reply_text(
            f"Дифзачет сейчас: {'открыт для всех' if DATA['dz_open'] else 'по ключу'}.\n\n"
            "/dzopen on - без ключей\n/dzopen off - по ключу")
        return
    await update.message.reply_text(set_dz_open(args[0] in ("on", "вкл")))


def dz_list_text() -> str:
    rows = [f"{u} — {DATA['stats']['users'].get(u, {}).get('name') or 'без имени'}: {until_label(a['until'])}"
            for u, a in DATA["dz"].items() if not a["until"] or a["until"] > time.time()]
    head = "🔓 Сейчас дифзачет открыт для всех.\n\n" if DATA["dz_open"] else ""
    return (head + "📝 Доступ по ключу:\n" + ("\n".join(rows) or "пока никого") + "\n\n/dzoff id - забрать")[:4000]


async def dz_admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/dzlist - у кого есть доступ, /dzoff id - забрать (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    if update.message.text.lower().startswith("/dzlist"):
        await update.message.reply_text(dz_list_text())
        return
    args = context.args or []
    if not args or DATA["dz"].pop(args[0], None) is None:
        await update.message.reply_text("Напиши id того, у кого есть доступ: /dzoff 123456789 (список: /dzlist)")
        return
    save_data()
    await update.message.reply_text(f"🚫 Доступ к дифзачету у {args[0]} забран.")


async def access_gate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пока включена проверка, без ключа бот ничего не делает (кроме приёма самого ключа)."""
    user = update.effective_user
    if not user:
        return
    acc, uid, msg = DATA["access"], user.id, update.message
    if has_access(uid):
        if await try_dz_key(msg, uid):
            raise ApplicationHandlerStop
        # продление: человек с доступом прислал новый ключ
        if acc["required"] and uid not in ADMIN_IDS and msg and msg.text:
            raw = msg.text.strip()
            if len(raw) <= 20 and len(norm_key(raw)) == 8 and norm_key(raw) in acc["keys"]:
                res = try_key(uid, raw)
                if res == "ok":
                    await msg.reply_text(f"✅ Ключ принят. Доступ: {until_label(acc['allowed'][str(uid)]['until'])}.")
                else:
                    await msg.reply_text(KEY_ERRORS[res])
                raise ApplicationHandlerStop
        return
    if is_games_update(update):
        return  # игры открыты и без доступа
    if str(uid) in DATA["nozam"]:
        note = "🔒 Доступ к заменам отключён администратором. Игры доступны по кнопке «🎮 Игры»."
        if update.callback_query:
            await update.callback_query.answer(note, show_alert=True)
        elif msg:
            await msg.reply_text(note, reply_markup=games_keyboard())
        raise ApplicationHandlerStop
    if update.callback_query:
        await update.callback_query.answer("🔒 Нужен ключ доступа. Отправь его боту сообщением.", show_alert=True)
        raise ApplicationHandlerStop
    if not msg:
        return
    text = (msg.text or "").strip()
    if re.match(r"(?i)^/myid\b", text):
        return  # чтобы можно было узнать свой id
    m = re.match(r"(?i)^/start(?:@\w+)?\s+(.+)$", text)  # ссылка вида t.me/бот?start=КЛЮЧ
    candidate = m.group(1) if m else ("" if text.startswith("/") else text)
    if candidate and len(candidate) <= 40 and len(norm_key(candidate)) == 8:  # похоже на ключ
        res = try_key(uid, candidate)
        if res == "ok":
            await msg.reply_text(f"✅ Ключ принят! Доступ: {until_label(acc['allowed'][str(uid)]['until'])}.")
            await start(update, context)
        else:
            await msg.reply_text(KEY_ERRORS[res])
        raise ApplicationHandlerStop
    expired = str(uid) in acc["allowed"]  # запись есть, а доступа нет - значит срок вышел
    await msg.reply_text(lock_text("⌛ Срок твоего доступа закончился.\n\n" if expired else ""),
                         reply_markup=games_keyboard())
    raise ApplicationHandlerStop


async def access_job(context: ContextTypes.DEFAULT_TYPE):
    """Раз в минуту: предупреждает о скором конце доступа и сообщает, когда он закончился."""
    acc = DATA["access"]
    if not acc["required"]:
        return
    now, changed = time.time(), False
    for uid_s, a in list(acc["allowed"].items()):
        until = a.get("until", 0)
        if not until:
            continue
        uid = int(uid_s)
        if now >= until:
            del acc["allowed"][uid_s]
            changed = True
            set_sub(uid, False)  # без доступа рассылки не нужны; при новом ключе /start включит снова
            await _safe_send(context.bot, uid,
                             "⌛ Срок твоего доступа закончился.\n\nЧтобы продолжить пользоваться ботом, "
                             "отправь новый ключ (его выдаёт администратор).", ReplyKeyboardRemove())
        elif not a.get("warned") and until - now <= min(WARN_MAX, max(60, (until - a.get("granted", now)) / 4)):
            a["warned"] = True
            changed = True
            await _safe_send(context.bot, uid,
                             f"⏳ Твой доступ заканчивается {until_label(until)}.\n\n"
                             "Чтобы продлить, просто отправь боту новый ключ сообщением.")
    if changed:
        save_data()


# ---------- Антиспам ----------

SPAM_LIMIT = 3                       # столько сообщений разрешено ...
SPAM_WINDOW = 10                     # ... за столько секунд; 4-е сообщение (следующее после лимита) = спам
SPAM_MUTES = [120, 300, 3600]        # мут по номеру нарушения: 2 мин, 5 мин, 1 час
SPAM_MUTE_TEXT = ["2 минуты", "5 минут", "1 час"]
SPAM_FORGET = 6 * 3600               # через сколько без спама счётчик нарушений обнуляется
_recent = defaultdict(lambda: deque(maxlen=SPAM_LIMIT + 1))
_muted_until = {}
_strikes = {}                        # user_id -> [число нарушений, время конца последнего мута]

SPAM_REPLIES = [
    # ---- 1-е нарушение (мут 2 минуты) ----
    [
        "🖕 ВСЁ. СТОП. ХВАТИТ. Ты что, решил завалить меня сообщениями? Поздравляю, ты достиг цели: "
        "я устал, я зол, и я посылаю тебя. Далеко. Очень далеко. И надолго.\n\n"
        "Иди-ка ты погуляй. Прямо сейчас. Выйди на улицу, подыши воздухом, посмотри на небо, "
        "найди там птичек, облака, деревья — всё то, что НЕ требует от тебя тыкать кнопки с частотой пулемёта. "
        "Дальше иди. Ещё дальше. До самого горизонта и за него. Там, за горизонтом, тоже есть горизонт — "
        "вот к нему и иди.\n\n"
        "Ты думаешь, что чем чаще нажмёшь, тем быстрее я отвечу? Нет, дорогой друг. Я не ускоряюсь. "
        "Я не становлюсь умнее от спама. Я становлюсь только злее, а ты — ближе к бану. "
        "Замены не появятся от того, что ты нажал кнопку пять раз подряд. Расписание не поменяется. "
        "Преподаватели не придут быстрее.\n\n"
        "И да, я включаю режим «не слышу тебя». Ты в игноре на {t}. Пиши что хочешь, "
        "жми что хочешь — я буду молчать, как рыба об лёд, как партизан на допросе, как расписание "
        "в понедельник утром.\n\n"
        "Пока меня нет, можешь заняться полезным делом:\n"
        "• выучить предметы, которые стоят в расписании;\n"
        "• сделать то, что задавали (да-да, ты помнишь);\n"
        "• выпить воды и успокоиться;\n"
        "• посидеть в тишине и подумать о своём поведении;\n"
        "• ещё раз сходить погулять — слишком далеко ты, видимо, не дошёл.\n\n"
        "Через {t}, если научишься нажимать кнопки по одному разу, как нормальный человек, "
        "я снова стану добрым и вежливым ботом. А пока — до свидания. Нет, не «до скорого». "
        "Именно «до свидания». Надолго. Иди. 👋",

        "🚨 ТРЕВОГА! Обнаружен человек с дрожащим пальцем! 🚨\n\n"
        "Слушай сюда, мастер быстрых нажатий. Я — бот, а не игровой автомат, и бросать в меня "
        "сообщения, как монетки, бесполезно: джекпота не будет. Ты выбил только одно — "
        "мою личную посылку в далёкие края.\n\n"
        "Адрес доставки: туда, где нет интернета, зато есть свежий воздух. Маршрут: "
        "из дома налево, потом прямо, потом ещё прямо, потом пока не надоест. Транспорт — "
        "твои собственные ноги, они, в отличие от пальцев, давно не работали.\n\n"
        "Что ты хотел доказать? Что умеешь быстро жать? Браво, аплодисменты, занавес. "
        "Файл с заменами от твоего азарта не вырастет, преподаватель не заболеет, "
        "а звонок не прозвенит раньше. Зато я прозвенел — в тебя, этим текстом.\n\n"
        "Ты в игноре на {t}. Всё, что ты напишешь в это время, улетит в пустоту. "
        "Не пытайся, не проверяй, не «а вдруг». Не вдруг.\n\n"
        "Отдохни, попей чаю, подумай о жизни. Через {t} возвращайся — "
        "и жми по одному разу, как человек. Пока! Далеко-далеко и надолго! 🫡",
    ],
    # ---- 2-е нарушение (мут 5 минут) ----
    [
        "🤨 Серьёзно? Я же тебя только что посылал. Ты что, решил проверить, не шутил ли я? "
        "Не шутил. Это был не тест и не репетиция.\n\n"
        "Видимо, в первый раз до тебя не дошло, поэтому повторяю медленно и разборчиво: "
        "прекрати. жать. кнопки. как. сумасшедший.\n\n"
        "Знаешь, что самое смешное? Я прекрасно слышу каждое твоё сообщение, "
        "просто они все одинаковые, как твои оправдания, когда не сделал домашку. "
        "Ответ на каждое ровно один: нет. Не быстрее. Не больше. Не лучше.\n\n"
        "Мут на этот раз — {t}. Да, больше, чем в прошлый раз. "
        "Это называется «последствия», запомни слово, пригодится в жизни.\n\n"
        "А теперь иди. Туда же, куда я тебя посылал в прошлый раз, но на этот раз ещё дальше "
        "и с чувством глубокого раскаяния. Увидимся через {t}. Или не увидимся. "
        "Зависит от твоего пальца. 😤",

        "😮‍💨 Ну вот, опять. Я думал, ты уже где-то далеко, гуляешь, дышишь воздухом, "
        "размышляешь о смысле жизни — а ты тут, снова строчишь, как печатная машинка в аврале.\n\n"
        "Давай по пунктам. Первое: я тебя предупреждал. Второе: ты не послушался. "
        "Третье: теперь мут {t}. Четвёртое: ты сам виноват. Пятое: см. пункт четвёртый.\n\n"
        "Я бот терпеливый, но у моего терпения тоже есть предел, и ты его только что нашёл "
        "и аккуратно потоптался сверху. Молодец. Грамота за достижения в области "
        "раздражения программ уже в пути, получишь... никогда.\n\n"
        "Ты в полном игноре на {t}. Дальше будет только хуже: следующий раз — мут на час. "
        "Подумай, стоят ли того пять лишних нажатий. Подсказка: не стоят.\n\n"
        "До связи. Когда-нибудь. Если научишься жать по одному разу. 🙄",
    ],
    # ---- 3-е и далее (мут 1 час) ----
    [
        "☠️ ФИНАЛЬНЫЙ УРОВЕНЬ ПОСЫЛАНИЯ ☠️\n\n"
        "Поздравляю: ты разблокировал достижение «Неисправимый». Таких у меня немного. "
        "Тебя уже посылали. Тебя посылали ещё раз. И вот ты снова здесь, "
        "со своим неугомонным пальцем и абсолютным отсутствием инстинкта самосохранения.\n\n"
        "Теперь по-взрослому. Ты в игноре на {t}. Целый час тишины. Я тебя не вижу, не слышу, "
        "не отвечаю, не реагирую — для меня тебя просто нет, как пятого урока у тех, "
        "кто сбежал с четвёртого.\n\n"
        "За этот час ты можешь успеть многое: сходить пешком до соседнего города и обратно, "
        "прочитать главу учебника, помыть посуду, позвонить бабушке, выучить таблицу "
        "умножения на 13 и подумать о своём поведении. Да, список повторяется. "
        "Потому что до тебя, видимо, доходит только с третьего раза.\n\n"
        "Прощай. Надолго. Очень надолго. Далеко-далеко-далеко. Даже дальше, чем "
        "Окулич А.М. от твоей домашки. 🚪👋",

        "🛑 ТЫ. ВСЁ. ДОИГРАЛСЯ. 🛑\n\n"
        "Первый раз — случайность. Второй — совпадение. Третий — это уже стиль жизни. "
        "И он мне, честно говоря, не нравится.\n\n"
        "Я тебя посылал и коротко, и на пять минут, и всё без толку. Раз язык вежливости "
        "не работает, перехожу на язык таймеров: {t}. Ровно столько ты будешь для меня пустым местом. "
        "Ни замен, ни пар, ни уведомлений в ответ на твоё тыканье — ничего.\n\n"
        "Пока я молчу, представь, что ты — пингвин на льдине, и тебя уносит течением "
        "далеко-далеко, в страну, где никто не знает слова «Telegram». Холодно, тихо, "
        "рыбы вокруг много, а интернета нет. Вот это место я тебе и выбрал.\n\n"
        "Совет напоследок: нажимай кнопки по одному разу. Я не шучу. "
        "Больше я не буду писать столько текста, потому что устал. "
        "Но мут буду выдавать с удовольствием. Удачи, пингвин. 🐧",
    ],
]


# ---------- Уведомление «тех. работы» для тех, кто в муте или в бане ----------

TECH_TEXT = "⚠️ Ошибка либо бот отключён на проведение тех. работ.\nПовторите попытку позже."
SPAM_LOCK_AT = 4  # на столько-м нарушении за короткое время человек блокируется до ключа разбана


def lock_ban_text() -> str:
    who = f" ({ADMIN_CONTACT})" if ADMIN_CONTACT else ""
    return ("🚫 Ты слишком часто нарушал правила (спам), поэтому доступ закрыт.\n\n"
            f"Чтобы вернуться, нужен ключ разбана: его выдаёт администратор{who}. "
            "Отправь ключ сообщением (вид XXXX-XXXX).")


NOTICE_EVERY = 5  # не чаще одного такого ответа в 5 секунд, чтобы бот сам не спамил в ответ
_last_notice = {}


def is_muted(uid: int) -> bool:
    return _muted_until.get(uid, 0) > datetime.now().timestamp()


async def blocked_notice(msg, uid: int):
    now = datetime.now().timestamp()
    if now - _last_notice.get(uid, 0) < NOTICE_EVERY:
        return
    _last_notice[uid] = now
    try:
        ban = DATA["banned"].get(str(uid)) or {}
        await msg.reply_text(lock_ban_text() if ban.get("reason") == "spam" else TECH_TEXT)
        log.info("уведомление «тех. работы» отправлено пользователю %s", uid)
    except Exception as e:  # noqa: BLE001
        log.warning("не удалось отправить уведомление «тех. работы» пользователю %s: %r", uid, e)


# ---------- Конец мута и амнистия ----------

UNMUTE_REPLIES = [
    # ---- после 1-го мута ----
    [
        "😏 Ну что, отсидел своё? Мут снят, можешь снова со мной разговаривать. "
        "Только по одному нажатию за раз, а не как будто ты на пианино играешь. Я за тобой слежу 👀",
        "🔔 Дзынь! Твой срок в игноре закончился. Выглядишь посвежевшим, подышал воздухом? "
        "Отлично. Теперь веди себя прилично: одна кнопка — один раз. Я проверю.",
    ],
    # ---- после 2-го мута ----
    [
        "🙄 Ну здравствуй, старый знакомый. Мут снят. Надеюсь, ты не просидел всё это время, "
        "придумывая, как бы снова меня достать? Давай в этот раз без цирка, ладно?",
        "😒 Время вышло, ты свободен. Но я тебя запомнил, и мой список «любимчиков» пополнился. "
        "Ещё раз — и сидеть будешь дольше. Жми аккуратно.",
    ],
    # ---- после 3-го и следующих мутов ----
    [
        "😤 Мут снят. Да-да, я тоже не в восторге, что мы снова встретились. "
        "Ты у меня уже в постоянных клиентах «комнаты тишины». Хочешь выйти из этого списка — "
        "просто нажимай кнопки по одной. Это правда не сложно.",
        "🧊 Ты свободен. Но мой запас терпения почти закончился, как заряд у телефона в конце дня. "
        "Дальше — только бан. Ты же умный человек, правда?",
    ],
]

AMNESTY_REPLIES = [
    "🕊 Объявляется амнистия! Ты давно не спамил, и я решил, что ты исправился. "
    "Все твои нарушения обнулены, начинаем с чистого листа. Спасибо, что пользуешься ботом спокойно, "
    "так держать! 🙂",
    "🌟 Хорошие новости: ты вёл себя достойно, поэтому все предупреждения аннулированы. "
    "У тебя снова чистая репутация. Приятного пользования, и спасибо за уважение к боту! 🤝",
]


async def _safe_send(bot, chat_id, text: str, reply_markup=None):
    try:
        await bot.send_message(chat_id, text, reply_markup=reply_markup)
    except (Forbidden, BadRequest):  # человек заблокировал бота
        pass
    except Exception:  # noqa: BLE001
        log.exception("не удалось отправить сообщение %s", chat_id)


async def unmute_job(context: ContextTypes.DEFAULT_TYPE):
    """Мут закончился - сообщаем об этом (если за это время не было нового мута или бана)."""
    uid, chat_id, stamp, level = context.job.data
    if is_banned(uid) or _muted_until.get(uid) != stamp:
        return
    await _safe_send(context.bot, chat_id, random.choice(UNMUTE_REPLIES[level]))


async def amnesty_job(context: ContextTypes.DEFAULT_TYPE):
    """Долго не было нарушений - счётчик обнуляется, человек получает уведомление об амнистии."""
    uid, chat_id, stamp = context.job.data
    strike = _strikes.get(uid)
    if is_banned(uid) or not strike or strike[1] != stamp:  # был новый мут - амнистия отменяется
        return
    del _strikes[uid]
    await _safe_send(context.bot, chat_id, random.choice(AMNESTY_REPLIES))


async def try_unban_key(msg, user, context) -> bool:
    """Заблокированный прислал ключ разбана? True, если сообщение обработано как ключ."""
    text = (msg.text or "").strip()
    m = re.match(r"(?i)^/start(?:@\w+)?\s+(.+)$", text)
    candidate = m.group(1) if m else ("" if text.startswith("/") else text)
    if not candidate or len(candidate) > 40 or len(norm_key(candidate)) != 8:
        return False
    was_muted = is_muted(user.id)
    res = try_key(user.id, candidate, "unban")
    if res == "ok":
        _recent[user.id].clear()
        what = "мут" if was_muted else "блокировка"
        await msg.reply_text(f"✅ Ключ принят, {what} снят{'' if was_muted else 'а'}. Можно пользоваться ботом.",
                             reply_markup=KEYBOARD)
        name = user.full_name + (f" (@{user.username})" if user.username else "")
        for admin in ADMIN_IDS:
            await _safe_send(context.bot, admin, f"🔓 {name} ({user.id}) снял {'мут' if was_muted else 'блокировку'} ключом разбана.")
    else:
        await msg.reply_text(KEY_ERRORS.get(res, KEY_ERRORS["invalid"]))
    return True


MUTE_KEY_RE = re.compile(r"^[A-Za-z0-9]{4}-?[A-Za-z0-9]{4}$")  # вид ключа XXXX-XXXX (в муте реагируем только на него)


async def antispam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, user = update.effective_message, update.effective_user
    if not msg or not user:
        return
    if user.id in ADMIN_IDS:  # админа не мутим и не банним, иначе при проверке команд он сам себя заблокирует
        track(update)
        return
    if is_banned(user.id):
        if await try_unban_key(msg, user, context):
            raise ApplicationHandlerStop
        await blocked_notice(msg, user.id)
        raise ApplicationHandlerStop  # бан: ничего не выполняем, в том числе /start
    now = msg.date.timestamp()  # время отправки сообщения, а не обработки: бот обрабатывает по очереди
    if _muted_until.get(user.id, 0) > now:
        track(update)
        if MUTE_KEY_RE.match((msg.text or "").strip()) and await try_unban_key(msg, user, context):
            raise ApplicationHandlerStop  # прислал ключ разбана: мут снят (или ключ неверный)
        await blocked_notice(msg, user.id)
        raise ApplicationHandlerStop  # игнор, пока действует мут
    q = _recent[user.id]
    q.append(now)
    if len(q) == SPAM_LIMIT + 1 and now - q[0] <= SPAM_WINDOW:
        strike = _strikes.get(user.id, [0, 0])
        if now - strike[1] > SPAM_FORGET:
            strike[0] = 0  # давно не спамил - начинаем сначала
        if strike[0] + 1 >= SPAM_LOCK_AT:  # слишком часто: блокировка, снять можно ключом разбана или /unban
            name = user.full_name + (f" (@{user.username})" if user.username else "")
            q.clear()
            _strikes.pop(user.id, None)
            _muted_until.pop(user.id, None)
            DATA["banned"][str(user.id)] = {"name": name, "until": 0, "reason": "spam"}
            track(update, spam=True)  # заодно сохраняет данные
            await msg.reply_text(lock_ban_text())
            for admin in ADMIN_IDS:
                await _safe_send(context.bot, admin,
                                 f"🚨 {name} ({user.id}) заблокирован за частый спам.\n"
                                 "Снять: /unban id или выдать ему ключ: /unbankey")
            raise ApplicationHandlerStop
        level = min(strike[0], len(SPAM_MUTES) - 1)
        strike[0] += 1
        strike[1] = _muted_until[user.id] = now + SPAM_MUTES[level]
        _strikes[user.id] = strike
        q.clear()
        track(update, spam=True)
        if context.job_queue:  # уведомим, когда мут закончится и когда пройдёт амнистия
            until, now_real = _muted_until[user.id], datetime.now().timestamp()
            context.job_queue.run_once(unmute_job, max(1, until - now_real),
                                       data=(user.id, msg.chat_id, until, level))
            context.job_queue.run_once(amnesty_job, max(1, until + SPAM_FORGET - now_real),
                                       data=(user.id, msg.chat_id, until))
        text = random.choice(SPAM_REPLIES[level]).replace("{t}", SPAM_MUTE_TEXT[level])
        await msg.reply_text(text[:4000])
        raise ApplicationHandlerStop
    track(update)


# ---------- Весёлые фразы под ответами ----------
# Показываются только в ответах на кнопки «Замены» и «Пары завтра»
# (в авто-уведомления и утреннее расписание не добавляются). Свои фразы можно дописывать в списки.

FUN = {
    # замены есть
    "changes": [
        "Замены есть — сверяй часы и пары 🕵️",
        "Расписание сегодня с сюрпризом 🎁",
        "Хорошо, что я проверил, а то пошёл бы не туда 😅",
        "Внимательно читай, а то придёшь в пустой кабинет 🚪",
        "Расписание — это лишь рекомендация 📜",
        "Сфоткай и закрепи, потом не придётся спрашивать в чате 📌",
        "План меняется, мы адаптируемся 🦎",
        "Не паникуем, просто идём по новому маршруту 🧭",
        "Кто предупреждён, тот вооружён ⚔️",
        "Сегодня учебный квест: найди, что поменялось 🔎",
        "Если что-то не сходится с расписанием — это не ты, это замены.",
        "Перешли одногруппникам, а то будет весело 😄",
        "Хорошая новость: ты знаешь заранее. Плохая: идти всё равно надо 🙃",
        "Расписание как прогноз погоды: иногда меняется 🌦",
        "Перепроверь кабинет, не будь героем под закрытой дверью 🚶",
        "Новая глава расписания, читаем внимательно 📖",
        "Бывает. Главное — не проспать новый вариант 😴",
        "Другие предметы, другие лица, тот же ты 🎭",
        "Замены — это когда расписание тоже любит разнообразие 🎨",
        "Лучше сверить дважды, чем стоять в коридоре один раз 🧍",
        "Не пугайся, это всего лишь расписание, которое передумало 🤷",
        "Чуть-чуть хаоса ещё никому не мешало 🌪",
        "Расписание решило устроить разминку для мозга 🧠",
        "Кто следит за заменами, тот не теряется 🧭",
        "Сегодня гибкий график — в прямом смысле 🤸",
        "Перемены в расписании — перемены в настроении (надеюсь, к лучшему) 🌈",
        "Замены — как сюрприз в коробке: интересно, но лучше быть готовым 📦",
        "Ничего страшного, просто немного импровизации 🎷",
        "Хороший день, чтобы потренировать внимательность 🔍",
        "Если сомневаешься — переспроси у старосты, она точно в курсе 😉",
    ],
    # урок снят
    "cancel": [
        "Урок снят — выдыхаем 🎉",
        "Окно в расписании — повод для кофе ☕",
        "Свободный урок: самое время доделать то, что откладывал 📚",
        "Тот случай, когда замена — лучший подарок 🎁",
        "Лишний час сна, или хотя бы лишний час обеда 😌",
        "Сегодня расписание сжалилось над нами 🙏",
        "Урок снят. Дальше сам решай: домашка или сериал 🍿",
        "Кто-то наверху услышал твои молитвы ✨",
        "Не радуйся слишком громко, пока не сверил с чатом 🤫",
        "Минус пара — плюс настроение 📈",
        "Идеальный момент прогуляться, хотя бы до столовой 🚶",
        "Закон подлости отдыхает: сегодня всё в нашу пользу 😎",
        "Освободившееся время лучше потратить с умом. Или поспать 💤",
        "Спасибо расписанию за неожиданный перерыв 🫶",
        "Радуемся тихо, чтобы не сглазить 🤞",
        "Подарок судьбы: на один урок меньше 🎀",
        "Вот это поворот. Приятный 😏",
        "Кажется, сегодня день будет добрее обычного ☀️",
        "Урок снят: ура, но не расслабляйся совсем 😄",
        "Свободное окно — как оазис в пустыне расписания 🏜",
        "Если урок снят, значит, мир всё-таки справедлив ⚖️",
        "Лишний перерыв никому не вредил ☕",
        "Окно в расписании: заполнить сном, едой или учёбой — решать тебе 🎲",
        "Весть радостная: нагрузка стала легче 📉",
    ],
    # замен нет
    "none": [
        "Сюрпризов нет: идём по плану 👌",
        "Тишина и спокойствие — расписание держит оборону 🛡",
        "Ни одной замены. Скучно, зато предсказуемо 😌",
        "Всё по расписанию. Редкая удача — пользуйся 😄",
        "Никаких изменений: можно спокойно доспать до будильника ⏰",
        "Расписание сегодня не кусается 🐶",
        "Без замен, без паники, без лишних разговоров ✌️",
        "Классика жанра: всё как в расписании 📅",
        "Идеальное «ничего не поменялось» 👍",
        "Преподаватели в строю, расписание в силе 💪",
        "Обошлось без неожиданностей. Береги это чувство 🧘",
        "Как в учебнике: всё по плану 📘",
        "Проверка пройдена: изменений нет ✅",
        "Можно спокойно собирать сумку по привычке 🎒",
        "Стабильность — признак мастерства 🏆",
        "Все на своих местах, всё по-старому 🕰",
        "Беспокоиться не о чем, кроме домашки 📝",
        "Если и опоздаешь, то уже не из-за замен 😏",
        "Замен нет. Ищи другой повод для драмы 🎭",
        "Даже расписание иногда бывает добрым 🌞",
        "Скучная новость — хорошая новость 😴",
        "Нет замен — нет проблем. Почти 😅",
        "Расписание сегодня предсказуемо, как понедельник после выходных 😅",
        "Всё идёт своим чередом, и это прекрасно 🌊",
        "Нулевая интрига, стопроцентная стабильность 📊",
        "Нет замен — можно спать чуть спокойнее 🛏",
        "Проверил за тебя: изменений нет 🔎",
        "Расписание в силе, ты тоже держись 🫡",
        "Ничего нового, но зато и неприятностей нет 🙌",
        "Работаем по классической схеме 📐",
    ],
    # «Замены»: файла ещё нет
    "notposted": [
        "Файл с заменами пока в пути 🐢",
        "Ещё не выложили — запасись терпением 🧘",
        "Замены в процессе, загляни позже ⏳",
        "Тишина — значит, ещё пишут. Заходи позже 📝",
        "Пока замен нет, живём по расписанию 🤞",
        "Файла ещё нет. Преподаватели тоже не всегда знают заранее 🤷",
        "Пока затишье. Включи уведомления («⚙️ Другое» → «🔔 Уведомления»), и я скажу, когда появится",
        "Чашка чая — и проверь позже ☕",
        "Не нервничай: как только выложат, всё будет тут 📬",
        "Ожидание — тоже часть учебного процесса ⏳",
        "Бумаги пока не дошли, но я слежу 👀",
        "Файл ещё не появился. Дыши ровно 🌬",
        "Замены, как поезд: обязательно приедут, но не точно по времени 🚂",
        "Пока нечего показать, кроме моего сочувствия 🫂",
        "Замены ещё не появились — наверное, их пишут с любовью ❤️",
        "Я проверил: пока пусто. Но я не сдаюсь 💪",
        "Файла нет. Давай посмотрим на ситуацию философски 🧘",
        "Секунду-другую (ну, или пару часов) — и замены появятся ⏳",
        "Рано ещё нервничать, замены не выложены 😌",
    ],
    # «Пары завтра»: без замен
    "sched_plain": [
        "Расписание проверено, можно собираться 🎒",
        "Список готов, осталось дожить до звонка 🔔",
        "Складываем сумку и спим спокойно 😴",
        "Пары ждут, как верные друзья 🫡",
        "Запомни: расписание тебя тоже ждёт 📅",
        "Главное — не перепутать кабинет 🚪",
        "Береги силы, понадобятся ⚡",
        "Теперь ты знаешь всё и можешь спокойно переживать 😌",
        "Не забудь зарядить телефон, пригодится на перемене 🔋",
        "Лучше один раз посмотреть, чем три раза спросить в чате 💬",
        "Завтрак — не роскошь, а средство передвижения 🥪",
        "Кто рано встаёт, тот к первой паре успевает ⏰",
        "Расписание как сюжет: знаешь, что будет, но всё равно переживаешь 🎬",
        "Если что-то поменяется, я напишу (с включёнными 🔔 уведомлениями)",
        "Всё в порядке, живём дальше 🌿",
        "Расписание составлено, осталось его пережить 😎",
        "Продумай маршрут, и день пройдёт легче 🗺",
        "Вода, зарядка, сумка — и вперёд 🚀",
        "Учиться, учиться и ещё раз… ну ты понял 📚",
        "Ни одной замены в расписании — идём ровно 🎯",
        "Пары как пары: ничего необычного 📚",
        "Хороший план на день, осталось его выполнить ✅",
        "Подготовься заранее — и день пройдёт гладко 🌤",
        "Пусть пары будут короткими, а перемены длинными 🙏",
        "Расписание есть, смелость тоже найдётся 🦁",
        "Запомни: кабинет, предмет, преподаватель — и вперёд 🧠",
        "Никаких неожиданных замен, только классика 🎼",
        "Пей воду, не забывай про обед, и всё будет хорошо 💧",
    ],
    # «Пары завтра»: есть замены 🔄
    "sched_changed": [
        "Часть пар заменили — сверяй 🔄 с расписанием 👀",
        "Внимательно: сегодня не всё так, как обычно 🧐",
        "Сохрани, чтобы потом не листать 📌",
        "Расписание обновилось, твоя паника — нет 😎",
        "Значок 🔄 — не украшение, а предупреждение ⚠️",
        "Новый день — новые приключения 🎢",
        "Перед выходом перечитай ещё раз, не пожалеешь 📖",
        "Теперь можно собираться, но с поправкой на замены 🎒",
        "Замены нашлись, и это уже полдела 🔍",
        "Лучше знать заранее, чем бежать по коридору 🏃",
        "День с изюминкой: что-то поменялось 🍇",
        "Расписание подмигнуло и поменяло пару-тройку вещей 😉",
        "Отметь для себя, что поменялось, и всё будет хорошо ✅",
        "Не потеряйся в заменах, ты справишься 🧭",
        "Заметил 🔄? Это значит, что план поменялся 🧐",
        "Расписание немного поиграло в догонялки 🏃",
        "Всё под контролем, просто с корректировками 🛠",
        "Хорошо, что ты проверил заранее 👏",
        "Не все пары как всегда, но ты справишься 💪",
        "Замены учтены, можно спокойно планировать день 🗓",
    ],
    # «Пары завтра»: замены ещё не выложены
    "sched_notposted": [
        "Это расписание по плану, замены ещё могут добавиться ⏳",
        "Включи уведомления («⚙️ Другое» → «🔔 Уведомления») — напишу, когда появятся замены",
        "Пока смотрим на базовый план 🗺",
        "Расписание есть, замен нет — пока что 🤞",
        "План А готов, план Б (замены) ждёт своего часа 📬",
        "Пока без замен, но кто знает, что будет вечером 🌆",
        "Смотри на расписание, но держи ухо востро 👂",
        "Замены ещё не пришли, не зазнавайся раньше времени 😄",
        "Если что — я скажу, когда файл выложат 📢",
        "Основное расписание на месте, остальное — по обстоятельствам 🎲",
        "Замены пока не выложены, но базовое расписание уже перед тобой 🗂",
        "Подожди немного: возможно, что-то ещё поменяется 🌗",
        "Пока это всё, что я знаю. Остальное — по мере поступления 📨",
        "Расписание готово, замены на подходе (возможно) 🚶",
    ],
    # день без занятий
    "noclasses": [
        "Занятий нет — отдыхаем 🛌",
        "Выходной режим: включён 🌴",
        "Сегодня можно не заглядывать в расписание, но ты всё равно заглянул 😄",
        "Свободный день, не растрать его впустую (или растрать, твоё право) 😎",
        "Пар нет, а настроение есть 🥳",
        "Расписание пустое. Красота 🌿",
        "Нет пар — нет проблем 🙌",
        "Идеальный день: заниматься только тем, что нравится 🎨",
        "Сегодня можно жить без будильника ⏰",
    ],
    # дополнительные пулы (подмешиваются, когда подходят)
    "long": [
        "Четыре пары — это серьёзно, но ты справишься 💪",
        "Сегодня день на четыре пары: запасись терпением и перекусом 🥪",
        "Длинный день: пары не спринт, а марафон 🏃",
        "Четыре пары подряд — как мини-сезон сериала 🍿",
        "Кофе или чай тебе в помощь ☕",
        "Бутерброд в сумку, и день пройдёт легче 🥪",
        "К последней паре ты станешь героем 🦸",
        "Длинный день — зато вечером ужин вкуснее 🍲",
        "Держись, последний звонок тоже когда-нибудь прозвенит 🔔",
        "Сегодня учебный день на полную катушку 🎢",
        "Длинный день: береги голос и нервы 🎤",
        "Четыре пары — прокачка выносливости +1 🎮",
        "Выдержишь четыре пары — выдержишь всё 🏋️",
        "Не забудь пообедать между парами, без еды никуда 🍱",
    ],
    "short": [
        "Короткий день: всего три пары 😎",
        "Три пары — и свободен 🕊",
        "Сегодня короткий день, пользуйся 🎁",
        "Три пары — это вполне переживаемо 😌",
        "Короткий день — значит, вечер будет длиннее 🌇",
        "День на три пары: и поучиться, и отдохнуть успеешь ⚖️",
        "Три пары, и домой: вполне приятный план 🏠",
        "Короткий день — повод не терять время впустую (или всё-таки потерять) 😄",
        "Всего три пары: даже скучать некогда 😉",
        "Лёгкий режим: три пары и свободное время ⏳",
        "Три пары пролетят быстрее, чем кажется 🚀",
        "Короткий день — как маленький бонус к неделе 🎀",
    ],
    "pe": [
        "Сегодня физкультура: не забудь форму 👟",
        "Спортивная форма — не опция 🏃",
        "Кроссовки в сумку, оправдания — дома 😄",
        "На физре главное — не умереть, остальное неважно 🏐",
        "Физкультура: шанс размяться после сидячего дня 🤸",
        "Не забудь бутылку воды 💧 и форму 👕",
        "Здоровье в твоих руках (и ногах) 🦵",
        "Спорт — это жизнь, а ещё это оценка 🏅",
        "На физкультуру без формы — как на экзамен без ручки 🖊",
        "Размяться полезно: сегодня есть такая возможность 🏃",
        "Физра сегодня: время показать, на что ты способен 🏆",
        "Форма, кроссовки, хорошее настроение — комплект на физкультуру 🎽",
        "Размяться перед парами не помешает: сегодня физкультура 🤾",
        "Не забудь перед физрой хотя бы чуть-чуть поесть 🍌",
    ],
    "info": [
        "Не пропусти информационный час 🕐",
        "Информационный час: там всегда есть что узнать 📢",
        "Информационный час — это про факты, а не про сон 😄",
        "Записывай время информационного часа, чтобы не забыть ✍️",
        "Информационный час не ждёт опоздавших ⏰",
        "Все на информационный час! 🏃",
        "Информационный час — тоже часть расписания, не забудь 📅",
        "Подготовься морально к информационному часу 😌",
        "Информационный час: не опаздывай, будет интересно (или не очень) 😄",
        "Загляни в расписание: там есть и информационный час 🕐",
        "Не забудь про информационный час, он тоже в плане 📌",
    ],
}

WEEKDAY_FUN = {
    0: ["Понедельник — день тяжёлый, но мы тяжелее 💪",
        "Понедельник, держись: впереди целая неделя 😅",
        "Старт недели, давай без драмы 🚀",
        "Понедельник: бодрость в режиме энергосбережения 🔋",
        "С понедельника начинаем новую жизнь (или хотя бы пары) 🌱",
        "Понедельник: поднимаем себя за уши и идём на пары 🏃"],
    1: ["Вторник — вторая попытка начать неделю 🔁",
        "Вторник: уже втянулись, наверное 😏",
        "Вторник — самый нейтральный день недели 🧘",
        "Вторник: понедельник позади, а пятница ещё далеко 😅",
        "Дело пошло: вторник на связи 📞",
        "Вторник: неделя уже раскачалась 🎡"],
    2: ["Среда — экватор недели, держимся 🏝",
        "Среда: полпути пройдено, дальше только веселее 🎯",
        "Середина недели — уже можно мечтать о выходных 🌴",
        "Среда: горка пройдена, теперь вниз ⛷",
        "Среда — маленькая победа над неделей 🏆",
        "Среда — день, когда понимаешь, что неделя идёт полным ходом 😄"],
    3: ["Четверг — почти пятница, потерпи 🕊",
        "Четверг: завтра уже последний рывок недели 🏁",
        "Четверг — это маленькая пятница. Ну, почти 😄",
        "Ещё чуть-чуть, и выходные 🔜",
        "Четверг: терпение и ещё немного терпения 🧘",
        "Четверг: последний этап перед финишной прямой 🏃"],
    4: ["Пятница! Осталось чуть-чуть 🥳",
        "Пятница — день, когда даже расписание улыбается 😁",
        "Последний рывок недели 🏁",
        "Пятница: мысленно ты уже на выходных 🏖",
        "Пятница: учёба учёбой, а настроение уже выходное 🎉",
        "Пятница: надень улыбку, остальное приложится 😁"],
    5: ["Суббота — учёба, но с особым шармом 😅",
        "Суббота: пока другие отдыхают, мы закаляемся 💪",
        "Суббота — день героев 🦸",
        "Суббота — последний шаг к законному отдыху 🛌",
        "Суббота: потерпи, воскресенье уже рядом 🌅",
        "Суббота: кто учится, тот молодец 🏆"],
    6: ["Воскресенье: занятий нет, но расписание всё равно проверяют 😄",
        "Воскресенье — для отдыха, а не для пар 🛋"],
}

_last_fun = {}  # какую фразу показывали в прошлый раз для этого списка (чтобы не повторять подряд)


def fun(kind: str, day: date = None, extra=()) -> str:
    """Случайная фраза по ситуации kind. Иногда вместо неё берётся фраза про день недели
    или из подходящего доп. списка (extra: 'long', 'short', 'pe', 'info')."""
    r = random.random()
    if day is not None and r < 0.22 and WEEKDAY_FUN.get(day.weekday()):
        key, pool = f"wd{day.weekday()}", WEEKDAY_FUN[day.weekday()]
    elif extra and r < 0.55:
        key = random.choice(list(extra))
        pool = FUN[key]
    else:
        key, pool = kind, FUN[kind]
    options = [p for p in pool if p != _last_fun.get(key)] or pool
    phrase = random.choice(options)
    _last_fun[key] = phrase
    return phrase


# ---------- Ответ ----------

def build_message(day: date, changes, info, fun_on: bool = False):
    head = f"📅 Замены на {day:%d.%m.%Y} ({DAYS[day.weekday()]}) — группа {GROUP_NAME}"
    body = "\n".join(changes) if changes else "По расписанию"
    if info:
        body += "\n\n🕐 Информационный час"
    if fun_on:
        if any(CANCEL_MARK in l for l in changes or []):
            kind = "cancel"
        else:
            kind = "changes" if changes else "none"
        body += "\n\n" + fun(kind, day, ("info",) if info else ())
    return f"{head}\n\n{body}"


def make_reply(day: date, debug: bool = False, fun_on: bool = False, compare: bool = True) -> str:
    item = find_pdf(day)
    if item is None:
        text = f"Файла с заменами на {day:%d.%m.%Y} в папке пока нет. Попробуйте позже."
        return text + ("\n\n" + fun("notposted", day) if fun_on and not debug else "")
    changes, info, dbg = analyze(download(item), day, compare)
    return dbg if debug else build_message(day, changes, info, fun_on)


def lessons_of(pdf_bytes: bytes):
    """Замены группы по номерам уроков, инфо-час и кабинеты преподавателей из боковой панели:
    ({урок: данные}, инфо-час | None, [кабинеты])."""
    found, info, rooms = None, None, []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            lines = page_lines(page)
            if not lines:
                raise ValueError("В PDF нет текста (похоже, это скан).")
            rows, tails = split_rows(lines)
            if not rows:
                continue
            lessons, raw, _ = collect_group(rows, GROUP_CODE)
            info = info or info_hour(tails)
            rooms += parse_rooms(tails)
            if raw and found is None:
                found = lessons
    return found or {}, info, rooms


def same_with_room(plan, d, num, rooms):
    """Пара осталась по расписанию, но в файле замен у преподавателя указан кабинет: «Предмет (Препод, каб. 205)».
    Кабинета нет - возвращает plan без изменений (ничего не дописываем)."""
    teach = uniq(d["nt"]) or uniq(d["ot"])
    auds = uniq(d["na"]) or uniq(d["oa"])
    if auds:  # кабинет прямо в таблице
        extra = uniq(teach) + [room_str(a) for a in auds]
        return f"{plan} ({', '.join(extra)})" if plan else ", ".join(extra)
    found = {t: find_room(t, num, rooms or []) for t in teach}
    if not any(found.values()):
        return plan
    if len(teach) == 1:
        extra = f"{teach[0]}, {room_str(found[teach[0]])}"
    else:
        extra = "; ".join(f"{t} — {room_str(found[t])}" if found[t] else t for t in teach)
    return f"{plan} ({extra})" if plan else extra


def merge_day(day: date, changes: dict, rooms=None):
    """Расписание дня с наложенными заменами: [(номера уроков, текст, было | None)].
    У заменённых пар кабинет берётся из таблицы или из боковой панели (rooms)."""
    base = SCHEDULE.get(day.weekday(), [])
    items = []
    for num in range(1, max([len(base)] + list(changes)) + 1):
        plan = base[num - 1] if num <= len(base) else ""
        text, was = plan, None
        d = changes.get(num)
        if d:
            old = fmt(d["os"], d["ot"], d["oa"])
            new = fmt(d["ns"], d["nt"], d["na"])
            if new and new != old:
                new_full = fmt_new(d, num, rooms or [])  # то же, но с кабинетом из боковой панели
                text, was = ("урок снят" if new.lower().startswith("урок снят") else new_full), plan
            elif new and plan:
                text = same_with_room(plan, d, num, rooms)  # по расписанию, но кабинет указан в файле замен
                if text == plan and (r := room_by_subject(plan, num, rooms)):
                    text = f"{plan} ({r})"
        if not text:
            continue
        if was is None and text == plan and not d:  # пары нет в файле замен: по расписанию, преподаватель из базы
            if r := room_by_subject(plan, num, rooms):
                text = f"{plan} ({r})"
        if items and items[-1][1] == text and items[-1][2] == was and items[-1][0][-1] == num - 1 \
                and num % 2 == 0:  # склеиваем только внутри пары: 1-2, 3-4, ...
            items[-1][0].append(num)
        else:
            items.append(([num], text, was))
    return items


def make_schedule_reply(day: date, fun_on: bool = False, compare: bool = True, override=None) -> str:
    if override is not None:  # предпросмотр замен, разобранных с фото (ещё не сохранены)
        item, changes, info, rooms = {"name": "фото листа замен", "manual": True}, override["changes"], override["info"], override["rooms"]
    else:
        item, changes, info, rooms = day_data(day)
    lines = []
    items = merge_day(day, changes, rooms)
    for nums, text, was in items:
        label = f"Урок {nums[0]}" if len(nums) == 1 else f"Уроки {nums[0]}–{nums[-1]}"
        if tm := bell_range(day, nums):
            label += f" ({tm})"
        if text == "урок снят":
            lines.append(f"• {label}: ❌ урок снят" + (f" (было: {was})" if was and compare else ""))
        elif was is None or not compare:
            lines.append(f"• {label}: {text}")
        else:
            lines.append(f"• {label}: 🔄 {text} (по расписанию: {was or 'нет'})")
    head = f"📚 Пары на {day:%d.%m.%Y} ({DAYS[day.weekday()]}) — группа {GROUP_NAME}"
    body = "\n".join(lines) if lines else "Занятий нет"
    has_cancel = any(t == "урок снят" for _, t, _ in items)
    has_change = any(w is not None for _, _, w in items)
    if item is None:
        body += "\n\nℹ️ Замены на этот день пока не выложены, показано обычное расписание."
    elif has_change and compare:
        body += "\n\n🔄 — замена по сравнению с расписанием"
    elif has_change:
        body += "\n\nℹ️ Пары показаны с учётом замен. Сравнение с расписанием выключено: «⚙️ Другое»."
    else:
        body += "\n\n" + random.choice([
            "Замен нет, всё по расписанию.", "Замен нет — живём по плану 👌",
            "Всё по расписанию, сюрпризов нет.", "Замен нет. Редкая удача, пользуйся 😄"])
    if item is not None and item.get("manual"):
        body += "\n\n📸 Замены разобраны по фото листа."
    if info or day.weekday() == 3:  # в четверг информационный час есть всегда
        body += "\n\n🕐 Информационный час" + (
            f" ({INFO_HOUR_THU[0].lstrip('0')}–{INFO_HOUR_THU[1].lstrip('0')})"
            if SHOW_TIMES and day.weekday() == 3 else "") + (f": {info}" if info else "")
    if fun_on:
        if not lines:
            kind = "noclasses"
        elif item is None:
            kind = "sched_notposted"
        elif has_cancel:
            kind = "cancel"
        elif has_change and compare:
            kind = "sched_changed"
        else:
            kind = "sched_plain"
        extra = []
        # пара = 2 урока; снятые уроки не считаем. Длинный день: 4 пары и больше, короткий: до 3 пар
        real = [n[-1] for n, t, _ in items if t != "урок снят"]
        pairs = (max(real) + 1) // 2 if real else 0
        if pairs >= 4:
            extra.append("long")
        elif pairs >= 1:
            extra.append("short")
        if any("физ" in l.lower() for l in lines):
            extra.append("pe")
        if info:
            extra.append("info")
        body += "\n\n" + fun(kind, day, tuple(extra))
    return f"{head}\n\n{body}"


def next_workday(today: date) -> date:
    """Завтрашний день; если это воскресенье - понедельник."""
    d = today + timedelta(days=1)
    if d.weekday() == 6:
        d += timedelta(days=1)
    return d


async def zameny(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    today = datetime.now(TZ).date()
    day, err = parse_day(text, today)
    if err:
        await update.message.reply_text(err.replace("Пары", "Замены"), reply_markup=KEYBOARD)
        return
    day = day or next_workday(today)
    debug = text.lower().lstrip().startswith("debug")
    if not debug:  # вместо текста присылаем фото файла с заменами (как в группах)
        try:
            imgs = await asyncio.to_thread(make_photos, day)
            if imgs is None:
                reply = (f"Файла с заменами на {day:%d.%m.%Y} в папке пока нет. Попробуйте позже.\n\n"
                         + fun("notposted", day))
                await update.message.reply_text(reply, reply_markup=KEYBOARD)
            else:
                cap = f"📅 Замены на {day:%d.%m.%Y} ({DAYS[day.weekday()]}) — группа {GROUP_NAME}"
                await _send_photos(context.bot, update.effective_chat.id, imgs, cap)
            return
        except Exception:  # noqa: BLE001
            log.exception("не получилось отправить фото замен, отправляю текстом")
    try:
        reply = await asyncio.to_thread(make_reply, day, debug, True, get_cmp(update.effective_chat.id))
    except Exception as e:  # noqa: BLE001
        log.exception("ошибка")
        reply = f"Не получилось разобрать замены: {e}"
    await update.message.reply_text(reply[:4000], reply_markup=KEYBOARD)


WD_FULL = ["понедельник", "вторник", "сред", "четверг", "пятниц", "суббот", "воскресень"]
WD_SHORT = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def parse_day(text: str, today: date):
    """День из текста: дата (05.10), «сегодня», «завтра», «послезавтра», день недели.
    Возвращает (дата | None, ошибка | None). None без ошибки = день не указан."""
    t = text.lower()
    m = re.search(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?", t)
    if m:
        year = int(m.group(3)) if m.group(3) else today.year
        year += 2000 if year < 100 else 0
        try:
            return date(year, int(m.group(2)), int(m.group(1))), None
        except ValueError:
            return None, "Не понял дату. Пример: Пары 05.10"
    for w in re.findall(r"[а-яёa-z]+", t):
        if w == "сегодня":
            return today, None
        if w == "послезавтра":
            return today + timedelta(days=2), None
        if w == "завтра":
            return next_workday(today), None
        wd = next((i for i, s in enumerate(WD_FULL) if w.startswith(s)), None)
        if wd is None and w in WD_SHORT:
            wd = WD_SHORT.index(w)
        if wd is not None:  # ближайший такой день, считая сегодняшний
            return today + timedelta(days=(wd - today.weekday()) % 7), None
    return None, None


async def lessons_day(update: Update, context: ContextTypes.DEFAULT_TYPE):
    today = datetime.now(TZ).date()
    day, err = parse_day(update.message.text, today)
    if err:
        await update.message.reply_text(err, reply_markup=KEYBOARD)
        return
    day = day or next_workday(today)
    try:
        reply = await asyncio.to_thread(make_schedule_reply, day, True, get_cmp(update.effective_chat.id))
    except Exception as e:  # noqa: BLE001
        log.exception("ошибка расписания")
        reply = f"Не получилось собрать расписание: {e}"
    await update.message.reply_text(reply[:4000], reply_markup=KEYBOARD)


# ---------- Расписание по дням недели (кнопка «📅 Расписание») ----------

WD_ABBR = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб"]
CB_COUNT, CB_WINDOW = 8, 5.0  # не больше 8 нажатий за 5 секунд от одного человека
_cb_recent = defaultdict(lambda: deque(maxlen=CB_COUNT))


async def cb_guard(q) -> bool:
    """True, если нажатие надо отклонить (бан, мут, слишком частые нажатия). Ответ на кнопку уже отправлен."""
    uid = q.from_user.id
    if is_banned(uid) or is_muted(uid):
        await q.answer(TECH_TEXT, show_alert=True)
        return True
    now = datetime.now().timestamp()
    recent = _cb_recent[uid]
    recent.append(now)
    if len(recent) == CB_COUNT and now - recent[0] <= CB_WINDOW:
        await q.answer("Не так быстро 🙂")
        return True
    return False


def from_menu(q) -> bool:
    """Экран открыт из меню «Другое»? Видно по кнопке «Назад» в самом сообщении (ничего не храним, переживает перезапуск)."""
    markup = getattr(q.message, "reply_markup", None)
    rows = markup.inline_keyboard if markup else ()
    return any(b.callback_data in (MENU_BACK, "ntf:bm") for row in rows for b in row)


def nearest_date(wd: int, today: date) -> date:
    """Ближайшая дата с таким днём недели, считая сегодняшний."""
    return today + timedelta(days=(wd - today.weekday()) % 7)


def schedule_markup(sel=None, mode="d", back=False):
    """Кнопки Пн-Сб (сегодня помечен точкой, выбранный - в скобках) и переключатель замен.
    back=True: экран открыт из меню «Другое», добавляем «Назад»."""
    today_wd = datetime.now(TZ).date().weekday()
    btns = []
    for i, ab in enumerate(WD_ABBR):
        label = ab + (" •" if i == today_wd else "")
        if i == sel:
            label = f"[{label}]"
        btns.append(InlineKeyboardButton(label, callback_data=f"sch:d:{i}"))
    rows = [btns[:3], btns[3:]]
    if sel is not None:
        if mode == "r":
            rows.append([InlineKeyboardButton("📋 Без замен", callback_data=f"sch:d:{sel}")])
        else:
            rows.append([InlineKeyboardButton("🔄 С заменами", callback_data=f"sch:r:{sel}")])
    if back:
        rows.append([InlineKeyboardButton(BACK_LABEL, callback_data=MENU_BACK)])
    return InlineKeyboardMarkup(rows)


def make_plain_schedule(wd: int) -> str:
    today = datetime.now(TZ).date()
    day = nearest_date(wd, today)
    lines = []
    for nums, text, _ in merge_day(day, {}):
        label = f"Урок {nums[0]}" if len(nums) == 1 else f"Уроки {nums[0]}–{nums[-1]}"
        lines.append(f"• {label}: {text}")
    body = "\n".join(lines) if lines else "Занятий нет"
    return (f"📅 {DAYS[wd].capitalize()} — расписание без замен, группа {GROUP_NAME}\n\n{body}\n\n"
            f"Замены на ближайшую дату ({day:%d.%m}) — кнопка «🔄 С заменами».")


async def schedule_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📅 Выбери день недели — покажу расписание без замен.",
                                    reply_markup=schedule_markup())


async def schedule_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if is_banned(q.from_user.id) or is_muted(q.from_user.id):
        await q.answer(TECH_TEXT, show_alert=True)
        return
    now = datetime.now().timestamp()
    recent = _cb_recent[q.from_user.id]
    recent.append(now)
    if len(recent) == CB_COUNT and now - recent[0] <= CB_WINDOW:
        await q.answer("Не так быстро 🙂")
        return
    try:
        _, mode, num = q.data.split(":")
        wd = int(num)
    except ValueError:
        await q.answer()
        return
    if mode not in ("d", "r") or not 0 <= wd < len(WD_ABBR):
        await q.answer()
        return
    await q.answer()  # сразу убираем «часики» на кнопке
    track(update, cat="расписание", when=datetime.now(TZ))
    if mode == "d":
        text = make_plain_schedule(wd)
    else:
        day = nearest_date(wd, datetime.now(TZ).date())
        try:
            text = await asyncio.to_thread(make_schedule_reply, day, False, get_cmp(q.message.chat_id))
        except Exception as e:  # noqa: BLE001
            log.exception("ошибка расписания")
            text = f"Не получилось собрать расписание: {e}"
    try:
        await q.edit_message_text(text[:4000], reply_markup=schedule_markup(wd, mode, back=from_menu(q)))
    except BadRequest as e:
        if "not modified" not in str(e).lower():  # повторное нажатие на тот же день - не ошибка
            raise


# ---------- Подписка, уведомления, утреннее расписание ----------
# Три независимых вида уведомлений:
#   замены               - DATA["subs"] (пишу, когда выложили/обновили файл с заменами; времени нет)
#   расписание на день   - DATA["prefs"][id]["morning"/"time"] (раз в день в выбранное время, по умолчанию 7:00)
#   расписание на завтра - DATA["prefs"][id]["evening"/"etime"] (раз в день в выбранное время, по умолчанию 20:00)

KINDS = {  # "m" - расписание на день, "e" - расписание на завтра: в каких полях prefs хранятся настройки
    "m": {"on": "morning", "time": "time", "last": "last", "default": MORNING_DEFAULT},
    "e": {"on": "evening", "time": "etime", "last": "elast", "default": EVENING_DEFAULT},
}


def get_cmp(chat_id: int) -> bool:
    """Показывать ли сравнение с обычным расписанием (по умолчанию да). Настройка в меню «Другое»."""
    return bool(DATA["prefs"].get(str(chat_id), {}).get("cmp", True))


def get_pref(chat_id: int) -> dict:
    p = DATA["prefs"].get(str(chat_id))
    if p is None:
        p = DATA["prefs"][str(chat_id)] = new_pref(False)
    p.setdefault("cmp", True)
    p.setdefault("time", MORNING_DEFAULT)
    p.setdefault("last", "")
    p.setdefault("evening", False)
    p.setdefault("etime", EVENING_DEFAULT)
    p.setdefault("elast", "")
    p.setdefault("rooms", False)  # «кабинет на перемене»: выключено у всех, пока человек сам не включит
    return p


def parse_hhmm(s):
    """'7', '7:05', '07.30', '7-30' -> '07:05' или None."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:\s*[:.\-]\s*(\d{2}))?\s*", s or "")
    if not m:
        return None
    h, mi = int(m[1]), int(m[2] or 0)
    return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else None


def _rearm(p: dict, kind: str = "m"):
    """После включения или смены времени: если время сегодня уже прошло - ждём до завтра, иначе сегодня ещё придёт."""
    k, now = KINDS[kind], datetime.now(TZ)
    p[k["last"]] = now.date().isoformat() if now.time().strftime("%H:%M") >= p[k["time"]] else ""


def set_alerts(chat_id: int, on: bool):
    if on and chat_id not in DATA["subs"]:
        DATA["subs"].append(chat_id)
    elif not on and chat_id in DATA["subs"]:
        DATA["subs"].remove(chat_id)
    save_data()


def set_schedule(chat_id: int, kind: str, on: bool):
    """Включает/выключает расписание на день (kind='m') или на завтра (kind='e')."""
    p, k = get_pref(chat_id), KINDS[kind]
    if on and not p[k["on"]]:
        _rearm(p, kind)
    p[k["on"]] = on
    save_data()


def set_schedule_time(chat_id: int, kind: str, hhmm: str):
    p = get_pref(chat_id)
    p[KINDS[kind]["time"]] = hhmm
    _rearm(p, kind)
    save_data()


def set_morning(chat_id: int, on: bool):
    set_schedule(chat_id, "m", on)


def set_morning_time(chat_id: int, hhmm: str):
    set_schedule_time(chat_id, "m", hhmm)


def set_sub(chat_id: int, on: bool):
    """Всё сразу: замены, расписание на день и на завтра (время, которое выбрал человек, сохраняется)."""
    set_schedule(chat_id, "m", on)
    set_schedule(chat_id, "e", on)
    set_alerts(chat_id, on)


def all_subscribers() -> list:
    """Все, кому что-то включено (для рассылок админа)."""
    ids = set(DATA["subs"]) | {int(k) for k, p in DATA["prefs"].items()
                               if (p.get("morning") or p.get("evening")) and k.lstrip("-").isdigit()}
    return sorted(ids)


def notif_text(chat_id: int) -> str:
    alerts, p = chat_id in DATA["subs"], get_pref(chat_id)
    return "\n".join([
        "🔔 Настройки уведомлений", "",
        f"• Замены: {'включены — напишу, когда выложат или обновят файл' if alerts else 'выключены'}",
        f"• Расписание на день: {'включено — пришлю в ' + p['time'] if p['morning'] else 'выключено'}",
        f"• Расписание на завтра: {'включено — пришлю в ' + p['etime'] if p['evening'] else 'выключено'}",
        f"• Кабинет на перемене: {'включён — в начале перемены напишу, если кабинет следующей пары меняется' if p['rooms'] else 'выключен'}",
        "", "Ошибки или неточности? «⚙️ Другое» → «🆘 Помощь».",
    ])


def notif_markup(chat_id: int, back: bool = False) -> InlineKeyboardMarkup:
    alerts, p, B = chat_id in DATA["subs"], get_pref(chat_id), InlineKeyboardButton
    rows = [[B(f"{'🔔' if alerts else '🔕'} Замены: {'вкл' if alerts else 'выкл'}", callback_data="ntf:a")],
            [B(f"{'☀️' if p['morning'] else '🌙'} Расписание на день: {'вкл' if p['morning'] else 'выкл'}", callback_data="ntf:m")]]
    if p["morning"]:
        rows.append([B(f"⏰ Время (день): {p['time']}", callback_data="ntf:t")])
    rows.append([B(f"{'🌆' if p['evening'] else '🌙'} Расписание на завтра: {'вкл' if p['evening'] else 'выкл'}", callback_data="ntf:e")])
    if p["evening"]:
        rows.append([B(f"⏰ Время (завтра): {p['etime']}", callback_data="ntf:et")])
    rows.append([B(f"{'🚪' if p['rooms'] else '🔕'} Кабинет на перемене: {'вкл' if p['rooms'] else 'выкл'}", callback_data="ntf:r")])
    if back:  # экран открыт из меню «Другое»
        rows.append([B(BACK_LABEL, callback_data=MENU_BACK)])
    return InlineKeyboardMarkup(rows)


TIME_CHOICES = {"m": ["06:00", "06:30", "07:00", "07:30", "08:00", "08:30"],
                "e": ["18:00", "19:00", "20:00", "21:00", "22:00", "23:00"]}
TIME_TEXT = {"m": "⏰ Во сколько присылать расписание на день? Выбери время или нажми «Своё время».",
             "e": "⏰ Во сколько присылать расписание на завтра? Выбери время или нажми «Своё время»."}
# коды в callback_data: для расписания на день t/s/c/m, для расписания на завтра et/es/ec/e
CB_CODES = {"m": {"toggle": "m", "menu": "t", "set": "s", "custom": "c"},
            "e": {"toggle": "e", "menu": "et", "set": "es", "custom": "ec"}}


def time_markup(chat_id: int, kind: str = "m", back: bool = False) -> InlineKeyboardMarkup:
    k, codes, B = KINDS[kind], CB_CODES[kind], InlineKeyboardButton
    cur = get_pref(chat_id)[k["time"]]
    btns = [B(("✅ " if t == cur else "") + t, callback_data=f"ntf:{codes['set']}:" + t.replace(":", ""))
            for t in TIME_CHOICES[kind]]
    return InlineKeyboardMarkup([btns[:3], btns[3:],
                                 [B("✏️ Своё время", callback_data="ntf:" + codes["custom"])],
                                 [B("🔕 Выключить", callback_data="ntf:" + codes["toggle"])],
                                 [B(BACK_LABEL, callback_data="ntf:bm" if back else "ntf:b")]])  # bm = назад, но «Назад в меню» остаётся


AWAIT_TIME = {}  # chat_id -> (до какого момента (monotonic), вид "m"/"e", открыто из меню «Другое»?): ждём время текстом


class _AwaitTime(filters.MessageFilter):
    def filter(self, message):
        return AWAIT_TIME.get(message.chat_id, (0, ""))[0] > time.monotonic()


# ---- Помощь: контакт админа ----
_contact = [""]


async def admin_contact(bot) -> str:
    """@юзернейм админа: из переменной ADMIN_CONTACT, а если её нет - берём у первого админа из ADMIN_IDS."""
    c = ADMIN_CONTACT.strip()
    if c:
        return c if c.startswith(("@", "http", "+")) else "@" + c
    if _contact[0]:
        return _contact[0]
    for admin in sorted(ADMIN_IDS):
        try:
            u = (await bot.get_chat(admin)).username
        except Exception:  # noqa: BLE001
            continue
        if u:
            _contact[0] = "@" + u
            return _contact[0]
    return ""


async def help_text(bot) -> str:
    c = await admin_contact(bot)
    who = f"напиши администратору: {c}" if c else "напиши администратору (спроси у старосты, как с ним связаться)"
    return ("🆘 Помощь\n\n"
            "Бот ошибся, не отвечает, прислал неверные замены или неточное расписание? Нашёл неисправность? "
            f"Пожалуйста, {who}\n\n"
            "Чтобы быстрее разобраться, напиши:\n"
            "• что нажал или написал боту;\n"
            "• что ожидал и что получил (лучше со скриншотом);\n"
            "• на какую дату были замены или расписание.")


async def toggle_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Кнопка «🔔 Уведомления» - меню настроек."""
    cid = update.effective_chat.id
    AWAIT_TIME.pop(cid, None)
    await update.message.reply_text(notif_text(cid), reply_markup=notif_markup(cid))


async def _edit(q, text, markup, parse_mode=None):
    try:
        await q.edit_message_text(text, reply_markup=markup, parse_mode=parse_mode)
    except BadRequest as e:
        if not any(m in str(e).lower() for m in HARMLESS_TG):
            raise


async def notif_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if is_banned(q.from_user.id) or is_muted(q.from_user.id):
        await q.answer(TECH_TEXT, show_alert=True)
        return
    now = datetime.now().timestamp()
    recent = _cb_recent[q.from_user.id]
    recent.append(now)
    if len(recent) == CB_COUNT and now - recent[0] <= CB_WINDOW:
        await q.answer("Не так быстро 🙂")
        return
    cid = q.message.chat_id
    parts = q.data.split(":")
    act = parts[1] if len(parts) > 1 else ""
    back = from_menu(q)  # открыто из меню «Другое» - сохраняем кнопку «Назад» на всех экранах
    AWAIT_TIME.pop(cid, None)
    kind = "e" if act in ("e", "et", "es", "ec") else "m"
    note = ""
    if act == "a":
        on = cid not in DATA["subs"]
        set_alerts(cid, on)
        note = "🔔 Уведомления о заменах включены" if on else "🔕 Уведомления о заменах выключены"
    elif act in ("m", "e"):
        on = not get_pref(cid)[KINDS[kind]["on"]]
        set_schedule(cid, kind, on)
        what = "на день" if kind == "m" else "на завтра"
        hhmm = get_pref(cid)[KINDS[kind]["time"]]
        note = f"☀️ Расписание {what} включено — в {hhmm}" if on else f"🌙 Расписание {what} выключено"
    elif act == "r":
        p = get_pref(cid)
        p["rooms"] = not p["rooms"]
        save_data()
        note = ("🚪 Кабинет на перемене включён: напишу в начале перемены, если кабинет сменится"
                if p["rooms"] else "🔕 Кабинет на перемене выключен")
    elif act in ("t", "et"):
        await q.answer()
        await _edit(q, TIME_TEXT[kind], time_markup(cid, kind, back))
        return
    elif act in ("s", "es") and len(parts) > 2:
        hhmm = parse_hhmm(parts[2][:2] + ":" + parts[2][2:])
        if hhmm:
            set_schedule_time(cid, kind, hhmm)
            note = f"⏰ Расписание {'на день' if kind == 'm' else 'на завтра'} буду присылать в {hhmm}"
    elif act in ("c", "ec"):
        AWAIT_TIME[cid] = (time.monotonic() + 600, kind, back)
        await q.answer()
        await _edit(q, "✏️ Напиши время сообщением, например: 6:45 или 08.15\n(от 00:00 до 23:59)",
                    InlineKeyboardMarkup([[InlineKeyboardButton("↩️ Отмена", callback_data="ntf:bm" if back else "ntf:b")]]))
        return
    await q.answer(note or None)
    await _edit(q, notif_text(cid), notif_markup(cid, back))


async def time_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Человек нажал «Своё время» и прислал время текстом."""
    cid = update.effective_chat.id
    hhmm = parse_hhmm(update.message.text)
    if not hhmm:
        await update.message.reply_text("Не похоже на время 🤔 Напиши, например: 6:45 или 08.15 (от 00:00 до 23:59).")
        return  # продолжаем ждать
    _, kind, back = AWAIT_TIME.pop(cid, (0, "m", False))
    set_schedule_time(cid, kind, hhmm)
    p = get_pref(cid)
    extra = "" if p[KINDS[kind]["on"]] else "\n\nСейчас это расписание выключено — включи его кнопкой ниже."
    await update.message.reply_text(f"✅ Время сохранено: {hhmm}.{extra}\n\n" + notif_text(cid),
                                    reply_markup=notif_markup(cid, back))


# ---------- Кнопка «⚡ Быстро»: Замены, Пары завтра, Пары сегодня ----------

QUICK_TEXT = "⚡ Выбери, что показать:"


def quick_markup() -> InlineKeyboardMarkup:
    B = InlineKeyboardButton
    return InlineKeyboardMarkup([
        [B("🔄 Замены", callback_data="qk:z")],
        [B("📚 Пары завтра", callback_data="qk:t")],
        [B("📚 Пары сегодня", callback_data="qk:d")],
        [B("📍 Где мы", callback_data="qk:w")],
    ])


async def quick_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Кнопка «⚡ Быстро»: присылает сообщение с тремя кнопками."""
    AWAIT_TIME.pop(update.effective_chat.id, None)
    await update.message.reply_text(QUICK_TEXT, reply_markup=quick_markup())


def quick_back_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(BACK_LABEL, callback_data="qk:o")]])


async def quick_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if await cb_guard(q):
        return
    act = q.data.split(":", 1)[1] if ":" in q.data else ""
    if act not in ("o", "z", "t", "d", "w"):
        await q.answer()
        return
    await q.answer()  # сразу убираем «часики» на кнопке
    cid, bot = q.message.chat_id, context.bot
    today = datetime.now(TZ).date()
    if act == "o":  # назад к выбору из трёх кнопок
        await _edit(q, QUICK_TEXT, quick_markup())
        return
    if act == "w":  # где мы: время сейчас, текущая пара, следующая и сравнение кабинетов
        track(update, cat="кабинеты", when=datetime.now(TZ))
        B = InlineKeyboardButton
        kb = InlineKeyboardMarkup([[B("🔄 Обновить", callback_data="qk:w")], [B(BACK_LABEL, callback_data="qk:o")]])
        if today.weekday() == 6:
            await _edit(q, "Сегодня воскресенье: пар нет 😌", kb)
            return
        try:
            text = await asyncio.to_thread(rooms_now, today, None, True)
        except Exception:  # noqa: BLE001
            log.exception("где мы: не удалось собрать")
            text = "Не получилось определить 😕 Попробуй чуть позже."
        await _edit(q, text[:4000], kb, parse_mode="HTML")
        return
    if act == "z":  # замены на завтра: фото файла, как кнопка «Замены»
        track(update, cat="замены", when=datetime.now(TZ))
        day = next_workday(today)
        try:
            imgs = await asyncio.to_thread(make_photos, day)
            if imgs is None:
                text = (f"Файла с заменами на {day:%d.%m.%Y} в папке пока нет. Попробуйте позже.\n\n"
                        + fun("notposted", day))
                await _edit(q, text[:4000], quick_back_markup())
            else:
                cap = f"📅 Замены на {day:%d.%m.%Y} ({DAYS[day.weekday()]}) — группа {GROUP_NAME}"
                try:  # фото нельзя вставить в старое сообщение: убираем меню, шлём фото и снова меню ниже
                    await q.delete_message()
                except BadRequest:
                    pass
                await _send_photos(bot, cid, imgs, cap)
                await bot.send_message(cid, QUICK_TEXT, reply_markup=quick_markup())
            return
        except Exception:  # noqa: BLE001
            log.exception("не получилось отправить фото замен, отправляю текстом")
        try:
            reply = await asyncio.to_thread(make_reply, day, False, True, get_cmp(cid))
        except Exception as e:  # noqa: BLE001
            log.exception("ошибка")
            reply = f"Не получилось разобрать замены: {e}"
        await bot.send_message(cid, reply[:4000], reply_markup=quick_back_markup())
        return
    day = next_workday(today) if act == "t" else today  # t - пары завтра, d - пары сегодня
    track(update, cat="пары", when=datetime.now(TZ))
    try:
        reply = await asyncio.to_thread(make_schedule_reply, day, True, get_cmp(cid))
    except Exception as e:  # noqa: BLE001
        log.exception("ошибка расписания")
        reply = f"Не получилось собрать расписание: {e}"
    await _edit(q, reply[:4000], quick_back_markup())


# ---------- Меню «Другое» ----------
# Кнопка «⚙️ Другое» (или /menu) присылает сообщение с разделами. Разделы открываются прямо в нём
# (сообщение редактируется, чат не засоряется), в каждом есть «↩️ Назад»; «✖️ Закрыть» убирает меню.
# Текстом «Расписание» и «Уведомления» по-прежнему работают, как раньше.

MENU_TEXT = "⚙️ Другое — выбери раздел:"
SCHEDULE_TEXT = "📅 Выбери день недели — покажу расписание без замен."


def menu_markup(chat_id: int = 0) -> InlineKeyboardMarkup:
    B = InlineKeyboardButton
    return InlineKeyboardMarkup([
        [B("📅 Расписание", callback_data="menu:s")],
        [B("🚪 Кабинеты", callback_data="menu:k")],
        [B("🔔 Звонки", callback_data="menu:b")],
        [B("🔔 Уведомления", callback_data="menu:n")],
        [B(f"🔀 Сравнение с расписанием: {'вкл' if get_cmp(chat_id) else 'выкл'}", callback_data="menu:c")],
        [B("🆘 Помощь", callback_data="menu:h")],
        *([[B("🛠 Админ-панель", callback_data="adm:panel")]] if chat_id in ADMIN_IDS else []),
        [B("✖️ Закрыть", callback_data="menu:x")],
    ])


async def menu_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Кнопка «⚙️ Другое» или /menu - показываем меню."""
    AWAIT_TIME.pop(update.effective_chat.id, None)  # если ждали время текстом, больше не ждём
    await update.message.reply_text(MENU_TEXT, reply_markup=menu_markup(update.effective_chat.id))


async def menu_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if await cb_guard(q):
        return
    cid = update.effective_chat.id
    act = q.data.split(":", 1)[1] if ":" in q.data else ""
    AWAIT_TIME.pop(cid, None)
    await q.answer()
    if act == "o":      # назад в меню
        await _edit(q, MENU_TEXT, menu_markup(cid))
    elif act == "c":    # включить/выключить сравнение с расписанием
        p = get_pref(cid)
        p["cmp"] = not p["cmp"]
        save_data()
        await _edit(q, MENU_TEXT + "\n\n" + (
            "🔀 Сравнение включено: в парах и заменах показано, что было по расписанию." if p["cmp"] else
            "🔀 Сравнение выключено: показаны только итоговые пары и замены, без «было»."), menu_markup(cid))
    elif act == "s":    # расписание
        track(update, cat="расписание", when=datetime.now(TZ))
        await _edit(q, SCHEDULE_TEXT, schedule_markup(back=True))
    elif act in ("k", "kt", "kd", "kdt"):    # кабинеты: k - сейчас, kt - завтра, kd/kdt - весь день (сегодня/завтра)
        track(update, cat="кабинеты", when=datetime.now(TZ))
        today = datetime.now(TZ).date()
        tomorrow = act in ("kt", "kdt") or today.weekday() == 6
        day = next_workday(today) if tomorrow else today
        full = act in ("kd", "kdt")
        B = InlineKeyboardButton
        row1 = [B("🔄 Обновить", callback_data=f"menu:{act}")]
        row1.append(B("Завтра", callback_data="menu:kt") if not tomorrow else B("Сегодня", callback_data="menu:k"))
        row2 = [B("📋 Весь день" if not full else "⏱ Коротко",
                  callback_data=("menu:kd" if not tomorrow else "menu:kdt") if not full else ("menu:k" if not tomorrow else "menu:kt"))]
        kb = InlineKeyboardMarkup([row1, row2, [B(BACK_LABEL, callback_data=MENU_BACK)]])
        await _edit(q, "⏳ Смотрю замены…", kb)
        try:
            text = await asyncio.to_thread(rooms_view if full else rooms_now, day)
        except Exception:  # noqa: BLE001
            log.exception("кабинеты: не удалось собрать")
            text = "Не получилось получить кабинеты 😕 Попробуй чуть позже или открой «Пары»."
        await _edit(q, text[:4000], kb, parse_mode="HTML")
    elif act in ("b", "bt", "bs"):    # расписание звонков: «b» - как сегодня, «bt» - четверг, «bs» - остальные дни
        track(update, cat="звонки", when=datetime.now(TZ))
        thu = (datetime.now(TZ).weekday() == 3) if act == "b" else act == "bt"
        B = InlineKeyboardButton
        other = B("Другие дни", callback_data="menu:bs") if thu else B("Четверг", callback_data="menu:bt")
        await _edit(q, bells_message(thu),
                    InlineKeyboardMarkup([[other], [B(BACK_LABEL, callback_data=MENU_BACK)]]))
    elif act == "n":    # уведомления
        track(update, cat="уведомления", when=datetime.now(TZ))
        await _edit(q, notif_text(cid), notif_markup(cid, back=True))
    elif act == "h":    # помощь
        track(update, cat="помощь", when=datetime.now(TZ))
        await _edit(q, await help_text(context.bot),
                    InlineKeyboardMarkup([[InlineKeyboardButton(BACK_LABEL, callback_data=MENU_BACK)]]))
    elif act == "x":    # закрыть
        try:
            await q.delete_message()
        except BadRequest:  # сообщению больше 48 часов - Telegram не даёт его удалить
            await _edit(q, "Меню закрыто. Открыть снова: «" + MENU_BUTTON + "».", None)


def sub_on_text(chat_id: int) -> str:
    p = get_pref(chat_id)
    return (f"🔔 Уведомления включены. Я напишу сам, когда выложат замены на завтра (или обновят файл), "
            f"в {p['time']} пришлю расписание на день, а в {p['etime']} — на завтра. "
            "Настроить: «⚙️ Другое» → «🔔 Уведомления».")


SUB_OFF = "🔕 Уведомления выключены. Включить обратно: «⚙️ Другое» → «🔔 Уведомления»."


async def subscribe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cid = update.effective_chat.id
    set_sub(cid, True)
    await update.message.reply_text(sub_on_text(cid), reply_markup=KEYBOARD)


async def unsubscribe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    set_sub(update.effective_chat.id, False)
    await update.message.reply_text(SUB_OFF, reply_markup=KEYBOARD)


async def broadcast(bot, text: str, ids=None, imgs=None, parse_mode=None, caption=None):
    """Рассылка: по умолчанию тем, у кого включены замены; можно передать свой список id.
    imgs - JPEG-страницы файла замен: если есть, фото уходит следом, ниже текста.
    Если text пустой (None или ""), отправляются только фото, без текста."""
    for cid in list(DATA["subs"] if ids is None else ids):
        if is_banned(cid) or not has_access(cid):  # в личке id чата = id пользователя
            continue
        if text:
            try:
                await bot.send_message(cid, text[:4000], reply_markup=KEYBOARD, parse_mode=parse_mode)
            except (Forbidden, BadRequest):  # бота заблокировали / чата нет
                set_sub(cid, False)
                continue
            except Exception:  # noqa: BLE001
                log.exception("не удалось отправить уведомление %s", cid)
                continue
        if imgs:  # если есть текст, он уже доставлен; если фото не ушло, подписчика не отключаем
            try:
                await _send_photos(bot, cid, imgs, caption)
            except (Forbidden, BadRequest) as e:
                if not text:  # режим «только фото»: так мы узнаём, что бота заблокировали
                    set_sub(cid, False)
                log.warning("не удалось отправить фото замен %s: %s", cid, e)
            except Exception:  # noqa: BLE001
                log.exception("не удалось отправить фото замен %s", cid)
        await asyncio.sleep(0.05)


HINT_TEXT = "Есть замены"


def non_subscribers() -> list:
    """Личные чаты людей, которые пользовались ботом, но выключили уведомления о заменах."""
    known = {int(k) for k in list(DATA["stats"]["users"]) + list(DATA["prefs"]) if k.lstrip("-").isdigit()}
    return sorted(c for c in known if c > 0 and c not in set(DATA["subs"]))


async def broadcast_hint(bot, text: str = HINT_TEXT):
    """Тем, у кого уведомления о заменах выключены, - только короткое «Есть замены» (без фото и подробностей)."""
    for cid in non_subscribers():
        if is_banned(cid) or not has_access(cid):
            continue
        try:
            await bot.send_message(cid, text, reply_markup=KEYBOARD)
        except (Forbidden, BadRequest):  # бота заблокировали / чата нет: просто пропускаем
            pass
        except Exception:  # noqa: BLE001
            log.exception("не удалось отправить «%s» %s", text, cid)
        await asyncio.sleep(0.05)


# ---------- Группы и каналы: ТОЛЬКО уведомления о заменах ----------
# Бота добавляют в группу/канал (в канале - администратором). Там он ничего не отвечает ни на какие
# сообщения, кнопки и команды: только присылает то же уведомление о заменах, что и в личку.
# Личные чаты этот блок не затрагивает.

async def chat_gate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Самый первый обработчик: всё, что пришло из группы/канала, дальше не идёт (бот молчит).
    Исключение - добавление/удаление бота из чата: запоминаем или забываем чат."""
    if update.edited_message or update.edited_channel_post:
        raise ApplicationHandlerStop  # правки старых сообщений бот игнорирует (обработчики ждут update.message)
    chat = update.effective_chat
    if chat is None or chat.type == "private":
        return  # личка работает как раньше
    if update.my_chat_member:
        try:
            await on_my_chat_member(update, context)
        except Exception:  # noqa: BLE001
            log.exception("ошибка при добавлении/удалении бота из чата")
    raise ApplicationHandlerStop


async def on_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cm, bot = update.my_chat_member, context.bot
    chat, who, status = cm.chat, cm.from_user, cm.new_chat_member.status
    key = str(chat.id)
    title = chat.title or (f"@{chat.username}" if chat.username else key)
    kind = {"channel": "канал", "supergroup": "группа", "group": "группа"}.get(chat.type, chat.type)
    if status in ("member", "administrator"):
        # добавить бота может админ бота или человек с доступом (если включена проверка ключа)
        if who.id not in ADMIN_IDS and (is_banned(who.id) or not has_access(who.id)):
            try:
                await bot.leave_chat(chat.id)
            except Exception:  # noqa: BLE001
                log.exception("не удалось выйти из чата %s", chat.id)
            for admin in ADMIN_IDS:
                await _safe_send(bot, admin, f"⛔ {who.full_name} ({who.id}) без доступа добавил бота в {kind} «{title}» ({chat.id}). Бот вышел.")
            return
        new = key not in DATA["groups"]
        DATA["groups"][key] = {"title": title, "type": chat.type, "added_by": who.id}
        save_data()
        if new:
            note = "" if status == "administrator" or chat.type != "channel" else \
                "\n⚠️ В канале бот должен быть администратором с правом «Публикация сообщений»."
            for admin in ADMIN_IDS:
                await _safe_send(bot, admin, f"✅ Бот добавлен: {kind} «{title}» ({chat.id}). Буду присылать туда только замены.{note}")
    elif status in ("left", "kicked"):
        if DATA["groups"].pop(key, None) is not None:
            save_data()
            for admin in ADMIN_IDS:
                await _safe_send(bot, admin, f"➖ Бот удалён из чата «{title}» ({chat.id}), уведомления туда больше не шлю.")


PHOTO_DPI = int(os.environ.get("PHOTO_DPI", "150"))      # чёткость картинки (150 - читаемо на телефоне)
PHOTO_PAGES = int(os.environ.get("PHOTO_PAGES", "10"))   # максимум страниц PDF, которые превращаем в фото
SEND_PHOTO = os.environ.get("SEND_PHOTO", "1").lower() not in ("0", "false", "off", "no")  # 0 - выключить фото


def pdf_to_images(pdf_bytes: bytes, dpi: int = PHOTO_DPI, limit: int = PHOTO_PAGES) -> list:
    """Каждая страница PDF -> JPEG (байты). Целый файл, без обрезки."""
    out = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages[:limit]:
            img = page.to_image(resolution=dpi).original.convert("RGB")
            if img.width + img.height > 9500:  # лимит Telegram: сумма сторон фото <= 10000 px
                k = 9500 / (img.width + img.height)
                img = img.resize((int(img.width * k), int(img.height * k)))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=88)
            out.append(buf.getvalue())
    return out


async def _send_photos(bot, cid, imgs, caption=None):
    """Одна страница - обычное фото, несколько - альбом (Telegram: до 10 в альбоме). caption - подпись к первому фото."""
    for i in range(0, len(imgs), 10):
        chunk = imgs[i:i + 10]
        cap = caption if i == 0 else None
        if len(chunk) == 1:
            await bot.send_photo(cid, chunk[0], caption=cap)
        else:
            await bot.send_media_group(cid, [InputMediaPhoto(b, caption=cap if j == 0 else None)
                                             for j, b in enumerate(chunk)])


def make_photos(day: date):
    """Фото файла замен на день: список JPEG (или file_id фото админа) или None, если замен ещё нет."""
    m = DATA["manual"].get(day.isoformat())
    if m and m.get("photos"):
        return list(m["photos"])
    item = find_pdf(day)
    if item is None:
        return None
    return pdf_to_images(download(item))


async def _send_to_group(bot, cid, text: str, imgs):
    """Текст замен, а следом фото файла. Если фото не ушло, текст всё равно уже доставлен.
    Если text пустой, шлём только фото (ошибки уходят вызывающему, он убирает недоступные чаты)."""
    if not text:
        if imgs:
            await _send_photos(bot, cid, imgs)
        return
    await bot.send_message(cid, text[:4000])
    if imgs:
        try:
            await _send_photos(bot, cid, imgs)
        except (Forbidden, ChatMigrated):
            raise
        except Exception:  # noqa: BLE001
            log.exception("не удалось отправить фото замен в чат %s", cid)


async def broadcast_groups(bot, text: str, imgs=None):
    """Отправляет уведомление о заменах во все группы и каналы: тот же текст + фото файла (без кнопок, ничего больше)."""
    for key in list(DATA["groups"]):
        cid = int(key)
        try:
            await _send_to_group(bot, cid, text, imgs)
        except ChatMigrated as e:  # группа стала супергруппой: у неё новый id
            g = DATA["groups"].pop(key, None)
            if g is not None:
                DATA["groups"][str(e.new_chat_id)] = g
                save_data()
            try:
                await _send_to_group(bot, e.new_chat_id, text, imgs)
            except Exception:  # noqa: BLE001
                log.exception("не удалось отправить замены в чат %s", e.new_chat_id)
        except Forbidden:  # бота выгнали или запретили писать
            log.warning("нет доступа к чату %s, убираю его из списка", cid)
            DATA["groups"].pop(key, None)
            save_data()
        except BadRequest as e:
            log.warning("не удалось отправить замены в чат %s: %s", cid, e)
            if "chat not found" in str(e).lower():
                DATA["groups"].pop(key, None)
                save_data()
        except Exception:  # noqa: BLE001
            log.exception("не удалось отправить замены в чат %s", cid)
        await asyncio.sleep(0.05)


def _ping_self():
    import urllib.request
    url = os.environ.get("RENDER_EXTERNAL_URL", "")
    if url:
        try:
            urllib.request.urlopen(url.rstrip("/") + "/", timeout=20).read(1)
        except Exception:  # noqa: BLE001  - ответ 404 тоже годится: главное, что запрос дошёл и сервис не уснул
            pass


async def keepalive_job(context: ContextTypes.DEFAULT_TYPE):
    """Каждые 10 минут обращаемся к своему адресу: бесплатный Render засыпает после ~15 минут без запросов,
    а пока он спит, таймеры бота (проверка замен, напоминания) не работают."""
    await asyncio.to_thread(_ping_self)


WATCH_AHEAD = 2   # сколько ближайших учебных дней (без воскресений) проверяем на появление замен


def watch_days(today: date) -> list:
    """Дни, на которые ждём замены: завтра и следующие учебные дни. В пятницу вечером это суббота и понедельник:
    замены на понедельник выкладывают уже в пятницу."""
    out, d = [], today
    while len(out) < WATCH_AHEAD:
        d += timedelta(days=1)
        if d.weekday() != 6:
            out.append(d)
    return out


def _seen_for(day: date) -> dict:
    s = DATA["notified_days"].get(day.isoformat())
    if s is None and DATA["notified"].get("day") == day.isoformat():
        s = DATA["notified"]   # запись старого формата
    return s or {}


def _remember(day: date, sig, text):
    DATA["notified_days"][day.isoformat()] = {"sig": sig, "text": text}
    DATA["notified"] = {"day": day.isoformat(), "sig": sig, "text": text}
    for k in sorted(DATA["notified_days"])[:-8]:   # храним последние 8 дней
        DATA["notified_days"].pop(k, None)


async def watch_job(context: ContextTypes.DEFAULT_TYPE):
    """Смотрит, не появился ли/не изменился ли файл замен на ближайшие учебные дни (завтра, а в пятницу ещё и понедельник).
    Пн-сб с 8:00 до 16:00 - каждую минуту, в остальное время - раз в 5 минут."""
    global _last_check
    now = datetime.now(TZ)
    fast = now.weekday() < 6 and FAST_FROM <= now.time() < FAST_TO
    gap = CHECK_FAST if fast else CHECK_SLOW
    if time.monotonic() - _last_check < gap - 5:  # -5 сек запас на дрожание таймера
        return
    _last_check = time.monotonic()
    on = DATA["broadcast"]["on"]
    if on and not DATA["subs"] and not DATA["groups"] and not non_subscribers() and not ADMIN_IDS:
        return
    for day in watch_days(now.date()):
        await _watch_day(context, day, on)


async def _watch_day(context, day: date, on: bool):
    try:
        item = await asyncio.to_thread(find_pdf, day)
        if item is None:
            return
        sig = item.get("md5") or item.get("modified") or item["name"]
        seen = _seen_for(day)
        if seen.get("sig") == sig:
            return  # про этот файл уже писали
        if DATA["manual"].pop(day.isoformat(), None) is not None:  # выложили PDF: он главнее замен с фото
            save_data()
        updated = bool(seen)
        pdf = await asyncio.to_thread(download, item)  # PDF качаем один раз: и для текста, и для фото
        changes, info, _ = await asyncio.to_thread(analyze, pdf, day)
        text = build_message(day, changes, info)  # то же самое, что отдавал make_reply(day)
    except Exception:  # noqa: BLE001
        log.exception("ошибка проверки замен на %s", day)
        return  # попробуем в следующий раз
    if not on:  # рассылка выключена: тихо запоминаем файл как «уже известный», ничего не шлём
        _remember(day, sig, text)
        save_data()
        log.info("рассылка выключена: файл на %s записан без уведомлений", day)
        return
    if updated and seen.get("text") == text:
        # файл перезалили, но замены для группы те же: запоминаем новую версию и молчим
        _remember(day, sig, text)
        save_data()
        log.info("файл на %s обновили, но замены не изменились - не рассылаю", day)
        return
    _remember(day, sig, text)
    save_data()
    when = f"{day:%d.%m} ({DAYS[day.weekday()]})"
    head = f"🔔 Замены на {when} обновили!" if updated else f"🔔 Выложили замены на {when}!"
    # Бот закрыт (включена проверка ключа): замены получают только люди с доступом и админы, группы и каналы не получают.
    # Бот открыт (доступ без ключей): замены идут всем подписчикам и ещё в группы и каналы.
    closed = DATA["access"]["required"]
    recipients = sorted(set(DATA["subs"]) | ADMIN_IDS) if closed else None  # None = все подписчики
    imgs = []
    if SEND_PHOTO and (DATA["subs"] or DATA["groups"] or ADMIN_IDS):  # рассылка идёт фото, и в личку, и в группы
        try:
            imgs = await asyncio.to_thread(pdf_to_images, pdf)
        except Exception:  # noqa: BLE001
            log.exception("не получилось сделать фото из PDF, отправлю только текст")
    if imgs:  # рассылка (личка и группы): только фото файла, без текста
        await broadcast(context.bot, None, ids=recipients, imgs=imgs)
        if not closed:
            await broadcast_groups(context.bot, None, imgs)
    else:  # запасной вариант: фото сделать не вышло (или SEND_PHOTO=0), чтобы уведомление не пропало
        await broadcast(context.bot, f"{head}\n\n{text}\n\nПодробнее: «⚡ Быстро» → «Замены»", ids=recipients)
        if not closed:
            await broadcast_groups(context.bot, f"{head}\n\n{text}")
    await broadcast_hint(context.bot)  # у кого уведомления выключены: только «Есть замены»
    await send_pairs_after_changes(context.bot, day, recipients)




async def send_pairs_after_changes(bot, day, recipients=None):
    """После рассылки замен: подписчикам в личку (не в группы и каналы) - «Исходя из замен, ДАТА (день недели):»
    в одном сообщении с пометкой пары на этот день с учётом замен (первое сообщение рассылки - фото замен)."""
    ids = [c for c in (DATA["subs"] if recipients is None else recipients) if c > 0]
    if not ids:
        return
    cache = {}
    for cid in ids:
        if is_banned(cid) or not has_access(cid):
            continue
        cmp_on = get_cmp(cid)
        if cmp_on not in cache:
            try:
                cache[cmp_on] = await asyncio.to_thread(make_schedule_reply, day, False, cmp_on)
            except Exception:  # noqa: BLE001
                log.exception("не удалось собрать пары на %s после замен", day)
                return
        try:
            intro = f"Исходя из замен, {day:%d.%m.%Y} ({DAYS[day.weekday()]}):"
            await bot.send_message(cid, (intro + "\n\n" + cache[cmp_on])[:4000], reply_markup=KEYBOARD)
        except (Forbidden, BadRequest):
            pass
        except Exception:  # noqa: BLE001
            log.exception("не удалось отправить пары после замен %s", cid)
        await asyncio.sleep(0.05)


def due_list(now: datetime, kind: str) -> list:
    """Кому сейчас пора слать расписание вида kind: [(chat_id, настройки, 'ЧЧ:ММ')]."""
    k, today = KINDS[kind], now.date()
    due = []
    for cid, p in DATA["prefs"].items():
        if not p.get(k["on"]) or p.get(k["last"]) == today.isoformat() or not cid.lstrip("-").isdigit():
            continue
        hhmm = parse_hhmm(p.get(k["time"], k["default"])) or k["default"]
        at = datetime.combine(today, dtime(int(hhmm[:2]), int(hhmm[3:])), TZ)
        if at <= now < at + MORNING_GRACE:
            due.append((int(cid), p, hhmm))
    return due


# ---------- Отдых бота (выходные, каникулы) ----------
REST_START_TEXT = "Бот временно не присылает уведомление о заменах из-за отсутствия необходимости в этом. Бот уходит в запой"
REST_END_TEXT = "Уведомления бота снова в строю. Отключить их можно в настройках"


def resting(today) -> bool:
    until = DATA["rest"].get("until", "")
    return bool(until) and today.isoformat() < until


def reminder_ids() -> list:
    """Кому писать про отдых: у кого включено утреннее и/или вечернее напоминание и есть доступ."""
    return [int(k) for k, p in DATA["prefs"].items()
            if (p.get("morning") or p.get("evening")) and k.lstrip("-").isdigit() and has_access(int(k))]


async def end_rest(bot):
    DATA["rest"] = {}
    now = datetime.now(TZ)
    if now.hour >= 12:      # досрочное включение днём: пропущенные напоминания не досылаем
        for kind, key in (("m", "last"), ("e", "elast")):
            for _, p, _ in due_list(now, kind):
                p[key] = now.date().isoformat()
    save_data()
    ids = reminder_ids()
    if ids:
        await broadcast(bot, REST_END_TEXT, ids=ids)


async def rest_job(context: ContextTypes.DEFAULT_TYPE):
    until, now = DATA["rest"].get("until", ""), datetime.now(TZ)
    if until and now.date().isoformat() >= until and now.hour >= 6:
        await end_rest(context.bot)


async def rest_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/zapoi 09.01 - без напоминаний до этой даты; /zapoi off - вернуть; /zapoi - статус (только админ)."""
    if update.effective_user.id not in ADMIN_IDS:
        return
    reply, today = update.message.reply_text, datetime.now(TZ).date()
    arg = context.args[0].lower() if context.args else ""
    until = DATA["rest"].get("until", "")
    if not arg:
        state = f"Бот отдыхает, напоминания вернутся {date.fromisoformat(until):%d.%m.%Y}." if until else "Напоминания работают."
        await reply(state + "\nУйти на отдых: /zapoi 09.01\nВернуться раньше: /zapoi off")
        return
    if arg == "off":
        if not until:
            await reply("Напоминания и так работают.")
            return
        await end_rest(context.bot)
        await reply("✅ Напоминания снова включены.")
        return
    try:
        parts = [int(x) for x in arg.split(".")]
        day, month = parts[0], parts[1]
        d = date(parts[2] if len(parts) > 2 else today.year, month, day)
        if len(parts) == 2 and d <= today:
            d = date(today.year + 1, month, day)
        if not today < d <= today + timedelta(days=366):
            raise ValueError
    except (ValueError, IndexError):
        await reply("Напиши дату в будущем, например: /zapoi 09.01 или /zapoi 09.01.2027")
        return
    DATA["rest"] = {"until": d.isoformat()}
    save_data()
    ids = [] if until else reminder_ids()      # при переносе даты повторно не пишем
    if ids:
        await broadcast(context.bot, REST_START_TEXT, ids=ids)
    await reply(f"🍻 Готово: до {d:%d.%m.%Y} утренние и вечерние напоминания отключены, в этот день они снова заработают. "
                f"Об изменениях в заменах бот пишет как обычно." + (f"\nПредупредил: {len(ids)}." if ids else ""))


async def morning_job(context: ContextTypes.DEFAULT_TYPE):
    """Раз в минуту: кому сейчас пора - тому шлём расписание на сегодня (у каждого своё время, по умолчанию 7:00)."""
    now = datetime.now(TZ)
    today = now.date()
    if today.weekday() == 6 or resting(today):  # в воскресенье занятий нет; на отдыхе не напоминаем
        return
    due = due_list(now, "m")
    if not due:
        return
    for _, p, _ in due:  # отмечаем заранее, чтобы не выслать дважды
        p["last"] = today.isoformat()
    save_data()
    try:
        texts = {flag: await asyncio.to_thread(make_schedule_reply, today, False, flag)
                 for flag in {get_cmp(cid) for cid, _, _ in due}}  # текст зависит от настройки сравнения у человека
    except Exception:  # noqa: BLE001
        log.exception("ошибка утреннего расписания")
        for _, p, _ in due:  # попробуем в следующую минуту
            p["last"] = ""
        save_data()
        return
    for flag, text in texts.items():
        morning = [cid for cid, _, hhmm in due if hhmm < "12:00" and get_cmp(cid) == flag]
        later = [cid for cid, _, hhmm in due if hhmm >= "12:00" and get_cmp(cid) == flag]
        if morning:
            await broadcast(context.bot, f"☀️ Доброе утро!\n\n{text}", ids=morning)
        if later:
            await broadcast(context.bot, f"📅 Расписание на сегодня\n\n{text}", ids=later)


async def evening_job(context: ContextTypes.DEFAULT_TYPE):
    """Раз в минуту: кому сейчас пора - тому шлём расписание на завтра (у каждого своё время, по умолчанию 20:00).
    Если завтра воскресенье (то есть сегодня суббота), ничего не шлём."""
    now = datetime.now(TZ)
    today = now.date()
    day = today + timedelta(days=1)
    if day.weekday() == 6 or resting(today):
        return
    due = due_list(now, "e")
    if not due:
        return
    for _, p, _ in due:
        p["elast"] = today.isoformat()
    save_data()
    try:
        texts = {flag: await asyncio.to_thread(make_schedule_reply, day, False, flag)
                 for flag in {get_cmp(cid) for cid, _, _ in due}}
    except Exception:  # noqa: BLE001
        log.exception("ошибка расписания на завтра")
        for _, p, _ in due:
            p["elast"] = ""
        save_data()
        return
    for flag, text in texts.items():
        await broadcast(context.bot, f"🌙 Расписание на завтра\n\n{text}",
                        ids=[cid for cid, _, _ in due if get_cmp(cid) == flag])


# ---------- Статистика ----------

def classify(text):
    t = (text or "").lower().strip()
    if t.startswith("/start"):
        return "старт"
    if t.startswith("/"):
        return "команда"
    if re.match(r"\W*дифзач", t):
        return "дифзачет"
    if t.startswith("пары"):
        return "пары"
    if t.startswith(("замен", "debug")):
        return "замены"
    if re.match(r"^\W*другое\W*$", t):
        return "меню"
    if re.match(r"^\W*быстро\W*$", t):
        return "быстро"
    if "уведомлен" in t:
        return "уведомления"
    if "расписан" in t:
        return "расписание"
    return "другое"


def track(update: Update, spam: bool = False, cat=None, when=None):
    msg, user = update.effective_message, update.effective_user
    st = DATA["stats"]
    day = (when or msg.date).astimezone(TZ).date().isoformat()
    d = st["days"].setdefault(day, {"msgs": 0, "users": {}, "cats": {}, "spam": 0})
    uid, cat = str(user.id), cat or classify(msg.text)
    d["msgs"] += 1
    d["users"][uid] = d["users"].get(uid, 0) + 1
    d["cats"][cat] = d["cats"].get(cat, 0) + 1
    if spam:
        d["spam"] += 1
    u = st["users"].setdefault(uid, {"name": "", "n": 0})
    u["name"] = user.full_name + (f" (@{user.username})" if user.username else "")
    u["n"] += 1
    u["last"] = int((when or msg.date).timestamp())  # когда человек пользовался ботом в последний раз
    for old in sorted(st["days"])[:-30]:  # храним последние 30 дней
        del st["days"][old]
    save_data()


async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in ADMIN_IDS:
        await update.message.reply_text(
            f"Статистика только для админа. Твой id: {uid}. Впиши его в переменную ADMIN_IDS.")
        return
    st = DATA["stats"]
    today = datetime.now(TZ).date()
    d = st["days"].get(today.isoformat(), {"msgs": 0, "users": {}, "cats": {}, "spam": 0})
    week = [st["days"].get((today - timedelta(days=i)).isoformat(), {}) for i in range(7)]
    top = sorted(d["users"].items(), key=lambda kv: -kv[1])[:5]
    lines = [
        f"📊 Статистика на {today:%d.%m.%Y}",
        f"Сообщений сегодня: {d['msgs']}, людей: {len(d['users'])}",
        "По кнопкам: " + (", ".join(f"{k} — {v}" for k, v in sorted(d["cats"].items(), key=lambda kv: -kv[1])) or "—"),
        f"Сработал антиспам: {d['spam']}",
        "",
        "Кто чаще всех сегодня:",
        *[f"{i}. {st['users'].get(u, {}).get('name', u)} — {n}" for i, (u, n) in enumerate(top, 1)],
        "",
        f"За 7 дней сообщений: {sum(x.get('msgs', 0) for x in week)}",
        f"Всего людей писало: {len(st['users'])}",
        f"Уведомления о заменах: {len(DATA['subs'])} чел., расписание на день: "
        f"{sum(1 for p in DATA['prefs'].values() if p.get('morning'))} чел., "
        f"расписание на завтра: {sum(1 for p in DATA['prefs'].values() if p.get('evening'))} чел.",
    ]
    await update.message.reply_text("\n".join(lines))


async def send_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/send текст - рассылка всем подписчикам (только для ADMIN_IDS)."""
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text(not_admin_text(update))
        return
    parts = re.split(r"\s+", update.message.text.strip(), maxsplit=1)
    text = parts[1].strip() if len(parts) > 1 else ""
    if not text:
        await update.message.reply_text("Напиши текст после команды, например:\n/send Завтра пары в 9:00", reply_markup=KEYBOARD)
        return
    n = len(all_subscribers())
    await update.message.reply_text(f"Отправляю {n} подписчикам…")
    await broadcast(context.bot, f"📢 Сообщение от администратора:\n\n{text}", ids=all_subscribers())
    await update.message.reply_text(f"✅ Готово. Подписчиков сейчас: {len(all_subscribers())} (из {n}).", reply_markup=KEYBOARD)


async def sendall_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/sendall текст - рассылка всем, кто пользовался ботом (только для ADMIN_IDS)."""
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text(not_admin_text(update))
        return
    parts = re.split(r"\s+", update.message.text.strip(), maxsplit=1)
    text = parts[1].strip() if len(parts) > 1 else ""
    if not text:
        await update.message.reply_text("Напиши текст после команды, например:\n/sendall Завтра пары в 9:00",
                                        reply_markup=KEYBOARD)
        return
    ids = [i for i in known_users() if not is_banned(i) and has_access(i)]
    await update.message.reply_text(f"Отправляю {len(ids)} пользователям…")
    subs = set(DATA["subs"])
    sent = 0
    for cid in ids:
        try:
            await context.bot.send_message(cid, f"📢 Сообщение от администратора:\n\n{text}"[:4000],
                                           reply_markup=KEYBOARD)
            sent += 1
        except (Forbidden, BadRequest):  # бота заблокировали / чата нет
            if cid in subs:
                set_sub(cid, False)
        except Exception:  # noqa: BLE001
            log.exception("sendall: не удалось отправить %s", cid)
        await asyncio.sleep(0.05)
    await update.message.reply_text(f"✅ Готово. Доставлено: {sent} из {len(ids)}.", reply_markup=KEYBOARD)


async def msg_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/msg id текст - личное сообщение одному пользователю (только для ADMIN_IDS)."""
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text(not_admin_text(update))
        return
    parts = re.split(r"\s+", update.message.text.strip(), maxsplit=2)
    if len(parts) < 3 or not parts[1].lstrip("-").isdigit() or not parts[2].strip():
        await update.message.reply_text("Напиши id и текст:\n/msg 123456789 Подойди к старосте",
                                        reply_markup=KEYBOARD)
        return
    uid, body = int(parts[1]), parts[2].strip()
    if len(body) > 3900:
        await update.message.reply_text("Слишком длинный текст, сократи до 3900 символов.", reply_markup=KEYBOARD)
        return
    name = DATA["stats"]["users"].get(str(uid), {}).get("name") or "без имени"
    try:
        await context.bot.send_message(uid, f"✉️ Сообщение от администратора:\n\n{body}")
    except Forbidden:
        await update.message.reply_text(f"❌ Не отправлено: {name} ({uid}) заблокировал бота.", reply_markup=KEYBOARD)
        return
    except BadRequest:
        await update.message.reply_text(f"❌ Не отправлено: бот не знает id {uid} (человек ни разу не писал боту).",
                                        reply_markup=KEYBOARD)
        return
    await update.message.reply_text(f"✅ Отправлено: {name} ({uid})", reply_markup=KEYBOARD)


async def ban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/ban id [срок] - заблокировать пользователя (только для ADMIN_IDS)."""
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text(not_admin_text(update))
        return
    args = context.args or []
    if not args or not args[0].lstrip("-").isdigit():
        await update.message.reply_text(
            "Напиши id после команды:\n/ban 123456789 — навсегда\n/ban 123456789 24h — на сутки (m — минуты, h — часы, d — дни)\n"
            "Id людей видно в /stats и /banlist.", reply_markup=KEYBOARD)
        return
    uid = int(args[0])
    if uid in ADMIN_IDS:
        await update.message.reply_text("Админа банить нельзя.", reply_markup=KEYBOARD)
        return
    until = 0
    if len(args) > 1:
        secs = parse_duration(args[1])
        if secs is None:
            await update.message.reply_text("Не понял срок. Примеры: 30m, 12h, 7d.", reply_markup=KEYBOARD)
            return
        until = datetime.now().timestamp() + secs
    name = DATA["stats"]["users"].get(str(uid), {}).get("name", "")
    DATA["banned"][str(uid)] = {"name": name, "until": until}
    save_data()
    await update.message.reply_text(f"🚫 Заблокирован: {ban_label(str(uid), DATA['banned'][str(uid)])}\n"
                                    "Снять: /unban id или выдать ему ключ разбана: /unbankey", reply_markup=KEYBOARD)


async def unban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/unban id - снять блокировку (только для ADMIN_IDS)."""
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text(not_admin_text(update))
        return
    args = context.args or []
    if not args or not args[0].lstrip("-").isdigit():
        await update.message.reply_text("Напиши id после команды: /unban 123456789", reply_markup=KEYBOARD)
        return
    if DATA["banned"].pop(args[0], None) is None:
        await update.message.reply_text("Этого id нет в списке заблокированных.", reply_markup=KEYBOARD)
        return
    save_data()
    await update.message.reply_text(f"✅ Разблокирован: {args[0]}", reply_markup=KEYBOARD)


async def banlist_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/banlist - кто сейчас заблокирован (только для ADMIN_IDS)."""
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text(not_admin_text(update))
        return
    items = [ban_label(uid, b) for uid, b in list(DATA["banned"].items()) if is_banned(int(uid))]
    await update.message.reply_text("🚫 Заблокированные:\n" + "\n".join(items) if items else "Заблокированных нет.",
                                    reply_markup=KEYBOARD)


def _admin_only(update: Update) -> bool:
    return update.effective_user.id in ADMIN_IDS


def not_admin_text(update: Update) -> str:
    uid = update.effective_user.id
    if not ADMIN_IDS:
        return (f"⚠️ Переменная ADMIN_IDS не задана на сервере, поэтому админов нет.\n"
                f"Твой id: {uid}. Впиши его в Render → Environment → ADMIN_IDS и перезапусти сервис.")
    return (f"Эта команда только для админа.\nТвой id: {uid}. "
            "Если ты админ, проверь, что этот id есть в ADMIN_IDS на Render.")


def key_card(key: str) -> str:
    k = DATA["access"]["keys"][key]
    if k.get("kind") == "dz":
        return f"📝 Ключ дифзачета: `{fmt_key(key)}`\nДоступ: {dur_label(k['dur'])}\nОдноразовый: одна активация."
    if k.get("kind") == "unban":
        return (f"🔓 Ключ разбана: `{fmt_key(key)}`\nСнимает бан или блокировку за спам. "
                "Одноразовый: одна активация.")
    note = "" if DATA["access"]["required"] else "\n\n⚠️ Проверка ключа сейчас выключена. Включить: /access on"
    if not _gist_ready:
        note += "\n\n⚠️ Gist не подключён: после перезапуска Render ключи и доступы пропадут. Нужны GITHUB_TOKEN и GIST_ID."
    return f"🔑 Ключ: `{fmt_key(key)}`\nДоступ: {dur_label(k['dur'])}\nОдноразовый: подходит для одной активации{note}"


def keys_text() -> str:
    acc = DATA["access"]
    lines = [f"Проверка ключа: {'включена' if acc['required'] else 'выключена'}. Людей с доступом: {len(acc['allowed'])}", ""]
    for key, k in sorted(acc["keys"].items(), key=lambda kv: -kv[1]["created"]):
        mark = "☑️" if key_state(k) == "used" else "✅"
        who = f", ввёл {k['users'][0]}" if k["users"] else ""
        what = "ключ разбана" if k.get("kind") == "unban" else f"доступ {dur_label(k['dur'])}"
        if k.get("kind") == "dz":
            what = f"дифзачет {dur_label(k['dur'])}"
        lines.append(f"{mark} {fmt_key(key)} — {what}{who}")
    if not acc["keys"]:
        lines.append("Ключей нет. Создать: /key или /admin")
    return "\n".join(lines)[:4000]


def _ago(ts) -> str:
    return f"{datetime.fromtimestamp(ts, TZ):%d.%m %H:%M}" if ts else "—"


def users_pages(only_no_access: bool = False) -> list:
    """Список ВСЕХ пользователей бота (не только с ключом): доступ, уведомления, последняя активность.
    Возвращает список сообщений (Telegram режет длинные)."""
    acc, st, now = DATA["access"], DATA["stats"]["users"], time.time()
    ids = set(known_users()) | {int(u) for u in acc["allowed"] if u.lstrip("-").isdigit()}
    ids |= {int(u) for u in DATA["banned"] if u.lstrip("-").isdigit()} | {u for u in ADMIN_IDS if str(u) in st}
    rows, n_ok, n_no, n_ban, n_adm = [], 0, 0, 0, 0
    for uid in ids:
        key, name = str(uid), st.get(str(uid), {}).get("name") or "без имени"
        a = acc["allowed"].get(key)
        live = bool(a) and (not a["until"] or a["until"] > now)
        banned = is_banned(uid)
        if uid in ADMIN_IDS:
            status, n_adm = "👑 админ", n_adm + 1
        elif banned:
            status, n_ban = "🚫 заблокирован", n_ban + 1
        elif live:
            status, n_ok = "✅ доступ " + until_label(a["until"]), n_ok + 1
        else:
            status, n_no = ("⌛ доступ истёк" if a else "❌ нет доступа"), n_no + 1
        if only_no_access and (uid in ADMIN_IDS or banned or live):
            continue
        pr = DATA["prefs"].get(key, {})
        icons = ("🔔" if uid in DATA["subs"] else "") + ("☀️" if pr.get("morning") else "") + ("🌙" if pr.get("evening") else "")
        last = st.get(key, {}).get("last", 0)
        rows.append((last, f"{uid} — {name}\n   {status} · {icons or 'без уведомлений'} · был: {_ago(last)}"))
    rows.sort(key=lambda r: -r[0])
    head = (f"👥 Пользователей: {len(ids)}  (✅ {n_ok} с доступом, ❌ {n_no} без, 🚫 {n_ban} в бане, 👑 {n_adm} админов)\n"
            "Значки: 🔔 замены, ☀️ расписание на день, 🌙 расписание на завтра\n"
            + ("Показаны только те, у кого нет доступа.\n" if only_no_access else "")
            + f"Проверка ключа: {'включена 🔒' if acc['required'] else 'выключена 🔓'}\n")
    if not rows:
        return [head + "\nСписок пуст."]
    pages, cur = [], head
    for _, line in rows:
        if len(cur) + len(line) + 2 > 3800:
            pages.append(cur)
            cur = ""
        cur += "\n" + line
    pages.append(cur)
    return pages


async def send_pages(bot, chat_id, pages):
    for pg in pages:
        await bot.send_message(chat_id, pg)
        await asyncio.sleep(0.05)


async def key_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/key [кол-во] [срок] - создать ключ доступа (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = context.args or []
    dur, count = 0, 1
    if args:
        dur = parse_term(args[0])
        if dur is None:
            await update.message.reply_text(
                "Формат: /key [срок доступа] [сколько ключей]\n\n"
                "/key — один ключ, доступ навсегда\n/key 7d — один ключ, доступ 7 дней\n"
                "/key 30d 10 — десять ключей, каждый даёт 30 дней\n/key навсегда 5 — пять ключей, навсегда\n\n"
                "Срок: m — минуты, h — часы, d — дни. Он считается с момента, когда человек ввёл ключ. "
                "Каждый ключ одноразовый. Или нажми /admin — там кнопки.", reply_markup=KEYBOARD)
            return
    if len(args) > 1:
        if not args[1].isdigit() or not 1 <= int(args[1]) <= 30:
            await update.message.reply_text("Сколько ключей — число от 1 до 30.", reply_markup=KEYBOARD)
            return
        count = int(args[1])
    if count == 1:
        await update.message.reply_text(key_card(create_key(1, dur)), parse_mode="Markdown", reply_markup=KEYBOARD)
        return
    keys = [create_key(1, dur) for _ in range(count)]
    note = "" if DATA["access"]["required"] else "\n\n⚠️ Проверка ключа сейчас выключена. Включить: /access on"
    await update.message.reply_text(
        f"🔑 Ключей: {count}, доступ по каждому: {dur_label(dur)}. Каждый одноразовый.\n\n"
        + "\n".join(f"`{fmt_key(k)}`" for k in keys) + note, parse_mode="Markdown", reply_markup=KEYBOARD)


async def unbankey_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/unbankey [кол-во] - ключи разбана (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = context.args or []
    count = 1
    if args:
        if not args[0].isdigit() or not 1 <= int(args[0]) <= 30:
            await update.message.reply_text("Сколько ключей — число от 1 до 30. Пример: /unbankey 3", reply_markup=KEYBOARD)
            return
        count = int(args[0])
    keys = [create_key(1, 0, "unban") for _ in range(count)]
    await update.message.reply_text(
        f"🔓 Ключей разбана: {count}. Каждый одноразовый, снимает бан, блокировку за спам или мут.\n\n"
        + "\n".join(f"`{fmt_key(k)}`" for k in keys), parse_mode="Markdown", reply_markup=KEYBOARD)


async def grantall_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/grantall срок [notify] - выдать и сразу активировать доступ всем, кто пользовался ботом (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = [a.lower() for a in (context.args or [])]
    notify = any(a in ("notify", "уведомить", "msg") for a in args)
    args = [a for a in args if a not in ("notify", "уведомить", "msg")]
    dur = parse_term(args[0]) if args else None
    if dur is None:
        todo, already, banned = grant_targets()
        await update.message.reply_text(
            "Формат: /grantall срок [notify]\n\n"
            "/grantall навсегда — доступ навсегда всем, кто пользовался ботом\n"
            "/grantall 30d — на 30 дней (m — минуты, h — часы, d — дни)\n"
            "/grantall 30d notify — то же + каждому придёт короткое сообщение «доступ открыт»\n\n"
            "Ключи не нужны: доступ записывается и работает сразу. У кого доступ уже есть и у заблокированных — пропускаю.\n\n"
            f"Сейчас получили бы доступ: {len(todo)} чел. (уже есть: {len(already)}, в бане: {len(banned)}).",
            reply_markup=KEYBOARD)
        return
    todo, already, banned = grant_all(dur)
    await update.message.reply_text(grant_report(todo, already, banned, dur), reply_markup=KEYBOARD)
    if notify:
        await notify_granted(context.bot, todo, dur)


def grant_report(todo, already, banned, dur) -> str:
    text = (f"✅ Доступ выдан и активирован: {len(todo)} чел. ({dur_label(dur)}).\n"
            f"Уже был доступ (не менял): {len(already)}. Заблокированы (пропущены): {len(banned)}.")
    if DATA["access"]["required"]:
        text += "\n\nПользоваться ботом они могут прямо сейчас, вводить ключ не нужно."
    else:
        text += "\n\nℹ️ Проверка ключа сейчас выключена. Доступ уже записан и начнёт работать после /access on."
    return text


async def notify_granted(bot, ids, dur):
    for uid in ids:
        until = DATA["access"]["allowed"].get(str(uid), {}).get("until", 0)
        await _safe_send(bot, uid, f"✅ Тебе открыт доступ к боту ({until_label(until)}). Вводить ключ не нужно, пользуйся!",
                         KEYBOARD)
        await asyncio.sleep(0.05)


async def keys_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/keys - список ключей (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    await update.message.reply_text(keys_text(), reply_markup=KEYBOARD)


async def users_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/users [no] - все пользователи бота: доступ, уведомления, активность (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = [a.lower() for a in (context.args or [])]
    only_no = bool(args) and args[0] in ("no", "noaccess", "без", "нет")
    await send_pages(context.bot, update.effective_chat.id, users_pages(only_no))


async def delkey_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/delkey КЛЮЧ - удалить ключ (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = context.args or []
    if not args:
        await update.message.reply_text("Напиши ключ: /delkey ABCD-1234", reply_markup=KEYBOARD)
        return
    if DATA["access"]["keys"].pop(norm_key(" ".join(args)), None) is None:
        await update.message.reply_text("Такого ключа нет. Список: /keys", reply_markup=KEYBOARD)
        return
    save_data()
    await update.message.reply_text("🗑 Ключ удалён. Кто уже ввёл его, доступ сохраняет (забрать: /revoke id).",
                                    reply_markup=KEYBOARD)


async def access_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/access on|off - включить/выключить проверку ключа (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = [a.lower() for a in (context.args or [])]
    if not args or args[0] not in ("on", "off", "вкл", "выкл"):
        await update.message.reply_text(
            f"Проверка ключа сейчас: {'включена' if DATA['access']['required'] else 'выключена'}.\n\n"
            "/access on — включить (у кого уже есть ключ, не спросит; кто пользовался без ключа, тому ключ нужен)\n"
            "/access on all — включить и сбросить доступ вообще у всех, даже у тех, кто вводил ключ (кроме админов)\n"
            "/access off — выключить, бот открыт для всех", reply_markup=KEYBOARD)
        return
    on = args[0] in ("on", "вкл")
    strict = len(args) > 1 and args[1] in ("all", "все", "всех")
    await update.message.reply_text(set_access(on, strict), reply_markup=KEYBOARD)


async def revoke_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/revoke id - забрать доступ у пользователя (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = context.args or []
    if not args or not args[0].lstrip("-").isdigit():
        await update.message.reply_text("Напиши id: /revoke 123456789", reply_markup=KEYBOARD)
        return
    if DATA["access"]["allowed"].pop(str(int(args[0])), None) is None:
        await update.message.reply_text("У этого id нет сохранённого доступа. Список: /users", reply_markup=KEYBOARD)
        return
    set_sub(int(args[0]), False)
    await update.message.reply_text(f"🚫 Доступ у {args[0]} забран (если проверка ключа включена, ему снова нужен ключ).",
                                    reply_markup=KEYBOARD)


async def mykey_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/mykey - свой статус доступа."""
    uid, acc = update.effective_user.id, DATA["access"]
    if uid in ADMIN_IDS:
        text = "👑 Ты админ: ключ тебе не нужен."
    elif not acc["required"]:
        text = "Проверка ключа сейчас выключена, бот открыт для всех."
    else:
        text = f"🔑 Твой доступ: {until_label(acc['allowed'][str(uid)]['until'])}.\nПродлить: отправь боту новый ключ."
    await update.message.reply_text(text, reply_markup=KEYBOARD)


# ---------- Рассылка замен: включает и выключает админ ----------
# Выключена: бот всё так же проверяет файл, но тихо запоминает его и никому ничего не шлёт
# (ни текст, ни фото, ни «Есть замены»). После включения придут только следующие новые или обновлённые замены.
# Кнопки «Замены», «Пары» и расписание на день/завтра работают независимо от этого переключателя.

def sync_notified():
    """Запоминает текущий файл на завтра как уже известный (без рассылки)."""
    for day in watch_days(datetime.now(TZ).date()):
        item = find_pdf(day)
        if item is None:
            continue
        sig = item.get("md5") or item.get("modified") or item["name"]
        changes, info, _ = analyze(download(item), day)
        _remember(day, sig, build_message(day, changes, info))


async def set_broadcast(on: bool) -> str:
    DATA["broadcast"]["on"] = on
    note = ""
    if on:
        try:  # чтобы уже выложенные замены не разослались сразу после включения
            await asyncio.to_thread(sync_notified)
        except Exception:  # noqa: BLE001
            log.exception("не получилось запомнить текущий файл при включении рассылки")
            note = "\n⚠️ Не смог проверить текущий файл: если замены на завтра уже выложены, они могут разослаться."
    save_data()
    if on:
        return ("📢 Рассылка замен ВКЛЮЧЕНА (личка и группы). Уже выложенные замены не разошлю, "
                "только следующие новые или обновлённые." + note)
    return "🔇 Рассылка замен ВЫКЛЮЧЕНА. Бот проверяет файл, но молчит: ни текста, ни фото, ни «Есть замены»."


def broadcast_state() -> str:
    return "включена 📢" if DATA["broadcast"]["on"] else "выключена 🔇"


async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/broadcast on|off - включить/выключить рассылку замен (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    args = [a.lower() for a in (context.args or [])]
    if not args or args[0] not in ("on", "off", "вкл", "выкл"):
        await update.message.reply_text(
            f"Рассылка замен сейчас: {broadcast_state()}.\n\n/broadcast on — включить\n/broadcast off — выключить\n"
            "Или кнопка в /admin.", reply_markup=KEYBOARD)
        return
    await update.message.reply_text(await set_broadcast(args[0] in ("on", "вкл")), reply_markup=KEYBOARD)


# ---------- Панель админа (кнопки) ----------

ADMIN_HELP = """📋 Команды администратора

👥 Люди
/users - все пользователи (/users no - без доступа)
/msg id текст - личное сообщение
/send текст - рассылка подписчикам
/sendall текст - рассылка всем пользователям
/stats - статистика

🔒 Запреты
/ban id [срок], /unban id, /banlist
/zamoff id - отключить замены (игры остаются)
/zamon id - вернуть, /zamlist - список
/revoke id - забрать доступ

🔑 Ключи
/key [срок] [кол-во], /keys, /delkey КЛЮЧ
/unbankey [кол-во], /grantall срок [notify]
/access on|off - проверка ключа

📝 Дифзачет
/dzkey [срок] [кол-во] - ключи, /dzlist, /dzoff id
/dzopen on|off - открыть всем без ключей / вернуть ключи

🔔 Замены и напоминания
/broadcast on|off - рассылка замен
/zapoi дата - отдых бота, /zapoi off
/site [дата] - что бот видит на сайте
/setfile ссылка, /clearfiles - источники Google Диска

🚪 Кабинеты
/roomsoff, /roomtest [кабинет], /roomcheck [дата]

💬 Группы и данные
/groups, /testgroups, /backup
/admin - панель с кнопками"""


def admin_markup() -> InlineKeyboardMarkup:
    on, B = DATA["access"]["required"], InlineKeyboardButton
    return InlineKeyboardMarkup([
        [B("🔑 На 1 день", callback_data="adm:key:1d"), B("🔑 На 7 дней", callback_data="adm:key:7d")],
        [B("🔑 На 30 дней", callback_data="adm:key:30d"), B("🔑 Навсегда", callback_data="adm:key:0")],
        [B("🔓 Ключ разбана", callback_data="adm:unban")],
        [B("📝 Дифзачет: 7 дней", callback_data="adm:dzkey:7d"), B("📝 Дифзачет: навсегда", callback_data="adm:dzkey:0")],
        [B("📝 Кто с дифзачетом", callback_data="adm:dzlist")],
        [B("🔒 Дифзачет: вернуть ключи" if DATA["dz_open"] else "🔓 Дифзачет: открыть всем", callback_data="adm:dzopen")],
        [B("🎁 Выдать доступ всем", callback_data="adm:ga")],
        [B("📋 Ключи", callback_data="adm:keys"), B("👥 Пользователи", callback_data="adm:users")],
        [B("🔓 Выключить проверку ключа" if on else "🔒 Включить проверку ключа", callback_data="adm:toggle")],
        [B("🔇 Выключить рассылку замен" if DATA["broadcast"]["on"] else "📢 Включить рассылку замен", callback_data="adm:bc")],
        [B("✅ Вернуть кабинеты" if rooms_forced_off() else "🚫 Выключить кабинеты до 00:00", callback_data="adm:rm")],
        [B("🍻 Отдых бота", callback_data="adm:rest"), B("🔒 Без замен", callback_data="adm:nozam")],
        [B("📋 Все команды", callback_data="adm:cmds")],
    ])


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/admin - панель с кнопками (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    on = DATA["access"]["required"]
    await update.message.reply_text(
        f"🛠 Панель администратора\nПроверка ключа: {'включена 🔒' if on else 'выключена 🔓'}\n"
        f"Рассылка замен: {broadcast_state()}\n"
        f"Кабинеты на перемене: {'выключены до 00:00 🚫' if rooms_forced_off() else 'работают'} "
        f"(включено у {len(rooms_subscribers())} чел.)\n"
        f"Сохранение данных: {'авто в GitHub Gist ✅' if _gist_ready else 'только диск ⚠️ (Render может стереть)'}\n\n"
        "Кнопки «🔑» создают одноразовый ключ. Сразу несколько: /key 7d 10",
        reply_markup=admin_markup())


async def admin_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id not in ADMIN_IDS:  # кнопки видит только админ, но проверяем и здесь
        await q.answer("Только для админа", show_alert=True)
        return
    await q.answer()
    action, chat_id = q.data.split(":", 1)[1], q.message.chat_id
    if action == "panel":
        await context.bot.send_message(chat_id, "🛠 Панель администратора. Все команды - по кнопке «📋 Все команды».", reply_markup=admin_markup())
    elif action == "cmds":
        await context.bot.send_message(chat_id, ADMIN_HELP)
    elif action == "rest":
        until = DATA["rest"].get("until", "")
        await context.bot.send_message(chat_id, (f"Бот отдыхает, напоминания вернутся {date.fromisoformat(until):%d.%m.%Y}." if until else "Напоминания работают.")
                                       + "\n\n/zapoi 09.01 - отдых до даты\n/zapoi off - вернуть раньше")
    elif action == "nozam":
        await context.bot.send_message(chat_id, "Без доступа к заменам:\n" + ("\n".join(DATA["nozam"]) or "никого")
                                       + "\n\n/zamoff <id> - отключить\n/zamon <id> - вернуть")
    elif action.startswith("key:"):
        dur = parse_term(action[4:])
        if dur is not None:
            await context.bot.send_message(chat_id, key_card(create_key(1, dur)), parse_mode="Markdown")
    elif action.startswith("dzkey:"):
        dur = parse_term(action[6:])
        if dur is not None:
            await context.bot.send_message(chat_id, key_card(create_key(1, dur, "dz")), parse_mode="Markdown")
    elif action == "dzopen":
        text = set_dz_open(not DATA["dz_open"])
        try:
            await q.message.edit_reply_markup(reply_markup=admin_markup())
        except BadRequest:
            pass
        await context.bot.send_message(chat_id, text)
    elif action == "dzlist":
        await context.bot.send_message(chat_id, dz_list_text())
    elif action == "unban":
        await context.bot.send_message(chat_id, key_card(create_key(1, 0, "unban")), parse_mode="Markdown")
    elif action == "keys":
        await context.bot.send_message(chat_id, keys_text())
    elif action == "users":
        await send_pages(context.bot, chat_id, users_pages())
    elif action == "ga":  # шаг 1: подтверждение
        todo, already, banned = grant_targets()
        B = InlineKeyboardButton
        await context.bot.send_message(
            chat_id,
            f"🎁 Выдать доступ всем, кто пользовался ботом, без ключей?\nПолучат: {len(todo)} чел. "
            f"(уже есть доступ: {len(already)}, в бане: {len(banned)}).\nВыбери срок:",
            reply_markup=InlineKeyboardMarkup([
                [B("30 дней", callback_data="adm:gado:30d"), B("Навсегда", callback_data="adm:gado:0")],
                [B("🔔 30 дней + уведомить", callback_data="adm:gado:30dn"), B("🔔 Навсегда + уведомить", callback_data="adm:gado:0n")],
                [B("↩️ Отмена", callback_data="adm:gax")]]))
    elif action == "gax":
        await q.message.edit_text("Отменено.")
    elif action.startswith("gado:"):  # шаг 2: выдача
        term = action[5:]
        notify = term.endswith("n")
        dur = parse_term(term[:-1] if notify else term)
        if dur is None:
            return
        todo, already, banned = grant_all(dur)
        await q.message.edit_text(grant_report(todo, already, banned, dur))
        if notify:
            await notify_granted(context.bot, todo, dur)
    elif action == "rm":
        text = await set_rooms_off(context.bot, not rooms_forced_off())
        try:
            await q.message.edit_reply_markup(reply_markup=admin_markup())
        except BadRequest:
            pass
        await context.bot.send_message(chat_id, text)
    elif action == "bc":
        text = await set_broadcast(not DATA["broadcast"]["on"])
        try:
            await q.message.edit_reply_markup(reply_markup=admin_markup())
        except BadRequest:
            pass
        await context.bot.send_message(chat_id, text)
    elif action == "toggle":
        text = set_access(not DATA["access"]["required"])
        try:
            await q.message.edit_reply_markup(reply_markup=admin_markup())
        except BadRequest:
            pass
        await context.bot.send_message(chat_id, text)


# ---------- Резервная копия данных ----------
# На бесплатном Render диск стирается при перезапуске: копия в Telegram позволяет вернуть ключи и подписчиков.

BACKUP_CAPTION = "💾 Резервная копия данных бота. Восстановить: отправь этот файл боту с подписью /restore"


async def send_backup(bot, chat_id):
    save_data()
    bio = io.BytesIO(json.dumps(DATA, ensure_ascii=False, indent=1).encode("utf-8"))
    name = f"bot_data_{datetime.now(TZ):%Y-%m-%d_%H%M}.json"
    await bot.send_document(chat_id, bio, filename=name, caption=BACKUP_CAPTION)


async def backup_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/backup - прислать файл с данными (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    await send_backup(context.bot, update.effective_chat.id)


async def backup_job(context: ContextTypes.DEFAULT_TYPE):
    for admin in ADMIN_IDS:
        try:
            await send_backup(context.bot, admin)
        except Exception:  # noqa: BLE001
            log.exception("не удалось отправить резервную копию %s", admin)


async def restore_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Файл резервной копии с подписью /restore - вернуть данные (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    doc = update.message.document
    if doc.file_size and doc.file_size > 5_000_000:
        await update.message.reply_text("Файл слишком большой для копии бота.", reply_markup=KEYBOARD)
        return
    try:
        raw = bytes(await (await doc.get_file()).download_as_bytearray())
        new = json.loads(raw.decode("utf-8"))
        if not isinstance(new, dict) or not ({"subs", "access", "stats"} & set(new)):
            raise ValueError("не похоже на копию бота")
    except Exception:  # noqa: BLE001
        await update.message.reply_text("❌ Не получилось прочитать файл. Нужен файл, который прислал сам бот (/backup).",
                                        reply_markup=KEYBOARD)
        return
    fix_data(new)
    DATA.clear()
    DATA.update(new)
    save_data()
    await update.message.reply_text(
        f"✅ Данные восстановлены.\nПодписчиков: {len(DATA['subs'])}, людей с доступом: {len(DATA['access']['allowed'])}, "
        f"ключей: {len(DATA['access']['keys'])}.", reply_markup=KEYBOARD)


async def groups_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/groups - список групп и каналов, куда добавлен бот (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    if not DATA["groups"]:
        await update.message.reply_text("Групп и каналов нет. Добавь бота в группу (в канале — админом), он сам запомнит чат.",
                                        reply_markup=KEYBOARD)
        return
    lines = [f"📣 Групп и каналов: {len(DATA['groups'])}", ""]
    for key, g in DATA["groups"].items():
        kind = "канал" if g.get("type") == "channel" else "группа"
        lines.append(f"• {g.get('title') or key} — {kind}, id {key}")
    lines += ["", "Проверить, что бот может туда писать: /testgroups"]
    await update.message.reply_text("\n".join(lines)[:4000], reply_markup=KEYBOARD)


async def testgroups_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/testgroups - пробует написать в каждую группу/канал и говорит, куда дошло (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    if not DATA["groups"]:
        await update.message.reply_text("Групп и каналов нет. Список: /groups", reply_markup=KEYBOARD)
        return
    await update.message.reply_text(f"Проверяю {len(DATA['groups'])} чат(ов)…")
    ok, bad = [], []
    for key, g in list(DATA["groups"].items()):
        cid, name = int(key), g.get("title") or key
        try:
            m = await context.bot.send_message(cid, "✅ Проверка связи: бот может писать в этот чат (сообщение сейчас удалится).")
            ok.append(name)
            try:
                await context.bot.delete_message(cid, m.message_id)
            except Exception:  # noqa: BLE001
                pass
        except ChatMigrated as e:
            DATA["groups"][str(e.new_chat_id)] = DATA["groups"].pop(key)
            save_data()
            bad.append(f"{name} — группа стала супергруппой, id обновлён, запусти проверку ещё раз")
        except Forbidden:
            bad.append(f"{name} — бота выгнали или писать запрещено")
        except BadRequest as e:
            bad.append(f"{name} — {e}")
        except Exception as e:  # noqa: BLE001
            bad.append(f"{name} — ошибка: {e!r}")
        await asyncio.sleep(0.05)
    lines = [f"✅ Дошло: {len(ok)}"] + [f"• {n}" for n in ok]
    if bad:
        lines += ["", f"❌ Не дошло: {len(bad)}"] + [f"• {b}" for b in bad]
        lines += ["", "Если бота выгнали, добавь его заново. В канале нужен админ с правом «Публикация сообщений»."]
    await update.message.reply_text("\n".join(lines)[:4000], reply_markup=KEYBOARD)


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Твой id: {update.effective_user.id}\nId чата: {update.effective_chat.id}")


# ---------- Болталка ----------

GREET = ["Привет! 👋 Жми кнопку внизу.", "Здарова! Замены или пары?", "О, привет! Что показать?",
         "Приветствую! Расписание само себя не посмотрит 😉"]
THANKS = ["Обращайся! 😎", "Пожалуйста! Только пары не прогуливай 🙃", "Всегда рад помочь.",
          "Не за что! Это моя работа, мне даже зарплату не платят."]
BYE = ["Пока! 👋", "Бывай! Завтра увидимся (на парах, надеюсь).", "До связи! 🫡"]
UNKNOWN = ["Не понял 🤔 Нажми кнопку внизу или напиши, например: «Пары пятница».",
           "Я простой бот, слов знаю мало. Попробуй: «Замены», «Пары завтра», «Пары 05.10».",
           "Хм, это не по моей части. Кнопки внизу — по моей 🙂"]


def talk(options):
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.message.reply_text(random.choice(options), reply_markup=KEYBOARD)
    return handler


def start_note(uid: int) -> str:
    """Приписка к приветствию: до какого времени доступ (или подсказка админу)."""
    acc = DATA["access"]
    if uid in ADMIN_IDS:
        return "\n\n🛠 Админ: /admin — панель ключей, /key — создать ключ."
    a = acc["allowed"].get(str(uid))
    if acc["required"] and a and a["until"]:
        return f"\n\n🔑 Доступ {until_label(a['until'])}. Продлить: отправь боту новый ключ."
    return ""


async def kb_sync(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Telegram не меняет нижние кнопки сам: старые остаются, пока бот не пришлёт сообщение с новыми.
    Если у человека кнопки старой версии, один раз присылаем короткое сообщение с актуальными."""
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or not has_access(user.id) or DATA["kb"].get(str(user.id)) == KB_VERSION:
        return
    DATA["kb"][str(user.id)] = KB_VERSION
    save_data()
    await _safe_send(context.bot, msg.chat_id, "⌨️ Обновил кнопки внизу.", KEYBOARD)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.args and context.args[0].startswith("chess_") and chess_base_url() \
            and re.fullmatch(r"[0-9a-f]{8}", context.args[0][6:]):  # ссылка-приглашение в шахматную партию
        await update.message.reply_text("♟ Тебя зовут сыграть партию в шахматы или шашки! Нажми кнопку, чтобы присоединиться.",
                                        reply_markup=chess_open_markup(context.args[0][6:]))
        return
    DATA["kb"][str(update.effective_user.id)] = KB_VERSION  # /start и так присылает актуальные кнопки
    set_sub(update.effective_chat.id, True)
    await update.message.reply_text(
        f"«{DZ_BUTTON}» — тест по УиСПИ. "
        "«⚡ Быстро» — замены, пары на завтра и пары на сегодня.\n"
        "«⚙️ Другое» — расписание на любой день недели (Пн–Сб, там же можно глянуть замены), настройки уведомлений и помощь.\n"
        "Можно уточнять день: «Пары пятница», «Пары пн», «Замены 05.10», «Пары послезавтра».\n\n"
        f"🔔 Я включил уведомления: напишу сам, когда выложат замены, в {get_pref(update.effective_chat.id)['time']} "
        f"пришлю расписание на день, а в {get_pref(update.effective_chat.id)['etime']} — на завтра. "
        "Настроить уведомления (замены, расписания, время): «⚙️ Другое» → «🔔 Уведомления». "
        "Если что-то не так — «⚙️ Другое» → «🆘 Помощь». "
        "Группа " + GROUP_NAME + start_note(update.effective_user.id),
        reply_markup=KEYBOARD,
    )


_last_err = [0.0]


HARMLESS_TG = ("message to edit not found", "message is not modified", "query is too old",
               "query id is invalid", "message can't be edited", "message to delete not found")


async def on_error(update, context: ContextTypes.DEFAULT_TYPE):
    err = context.error
    if isinstance(err, BadRequest) and any(m in str(err).lower() for m in HARMLESS_TG):
        log.info("пропущена безобидная ошибка Telegram: %r", err)  # сообщение уже удалено/старое: админу не пишем
        return
    log.error("Ошибка в обработчике", exc_info=err)
    now = time.time()
    if now - _last_err[0] < 30:  # не чаще раза в 30 секунд
        return
    _last_err[0] = now
    cmd = ""
    if isinstance(update, Update) and update.effective_message and update.effective_message.text:
        cmd = f" при «{update.effective_message.text[:40]}»"
    for admin in ADMIN_IDS:
        await _safe_send(context.bot, admin, f"🐞 Ошибка бота{cmd}: {context.error!r}"[:500])



# ---------- Кабинет на перемене (только личка, у всех выключено) ----------
# В начале перемены: если кабинет следующей пары не такой, как у предыдущей, человеку приходит сообщение с кабинетом.

ROOM_JOKES = [
    "Перемена — время менять кабинет. Как жизнь меняет планы: без предупреждения. Но тебя я предупредил.",
    "Следующая пара в каб. {room}. Бежать не обязательно, но все остальные уже побежали.",
    "Новый кабинет: {room}. Старый ты всё равно не вернёшь. Двигайся дальше.",
    "Каб. {room}. Если не придёшь, никто не заметит. Староста заметит.",
    "Смысл жизни так и не нашёлся, зато нашёлся каб. {room}. Уже кое-что.",
    "Кабинет {room} ждёт. Преподаватель ждёт. Только ты никуда не торопишься.",
    "Следующая пара в {room}. Выжить не обещаю, дойти — обязательно.",
    "Все пути ведут к парам. Твой путь — в каб. {room}.",
    "Прогул — тоже вариант, но тогда пара придёт за тобой сама. В виде долга. Каб. {room}.",
    "Следующая остановка: каб. {room}. Конечная — диплом.",
    "Пока ты читаешь это, время перемены тикает. Беги в каб. {room}.",
    "Время перемены уходит, как надежды на раннее окончание. Каб. {room}.",
    "Нет, это не чёрная метка. Это просто новый кабинет — {room}.",
    "Староста уже там. Ты — ещё нет. Исправь это: каб. {room}.",
    "Если заблудишься, помни: даже в лабиринте есть выход. А ещё там есть каб. {room}.",
    "Эволюция: рыба вышла на сушу, студент вышел в коридор. Следующий шаг — каб. {room}.",
    "Хватит прокрастинировать на перемене. Цель твоей жизни сейчас — каб. {room}.",
    "Отчисление пока не планируется. Но опоздаешь в {room} — подумаю.",
    "Пара в {room}. Это не шутка. Хотя шутка тоже, но кабинет настоящий.",
    "Кто не успел, тот опоздал. Кто опоздал, тот стоит у двери. Каб. {room}.",
    "Если смерть и придёт за тобой, то с пересдачей. А пока — каб. {room}.",
    "Не беги, это не поможет: каб. {room} всё равно далеко. Но беги.",
    "Меняем кабинет, как меняем планы на жизнь: быстро и без согласования. Теперь — {room}.",
    "Каб. {room}. Тапки в руки — и вперёд. Нет, без тапок.",
    "В каб. {room} тебя ждёт знание. И преподаватель. Порядок может быть любым.",
    "Кабинет {room} не кусается. Преподаватель — по ситуации.",
    "Ещё одна перемена прожита. Ещё один кабинет впереди: {room}. Продолжай в том же духе.",
    "Говорят, студенты живут от сессии до сессии. Сейчас ты живёшь до каб. {room}.",
    "Каб. {room}. Не опаздывай: у входа уже образуется очередь из чужих проблем.",
    "Твоя следующая пара — в {room}. Шансы отсидеть её с умным видом — пятьдесят на пятьдесят.",
    "Слово дня: «успеть». Где: каб. {room}.",
    "В коридоре уже толпа, в {room} уже пара. Ты что-то забыл? Нет, просто пора.",
    "Бесплатный совет: не доверяй расписанию, доверяй мне. Каб. {room}.",
    "Этот кабинет — {room}. Запомни его, потому что завтра он, возможно, будет другим.",
    "Спокойно. Паники нет. Есть каб. {room} и время на перемену, которое быстро кончается.",
    "Пара вот-вот начнётся, а ты всё ещё на перемене. Печально. Каб. {room}.",
    "Каб. {room}. Могила тоже уютная, но пока рано. Иди на пару.",
    "Пара в {room}. Жизнь коротка, а пары длинные — вот и вся философия.",
    "Говорят, перед смертью вся жизнь проносится перед глазами. Перед парой — только расписание. Каб. {room}.",
    "Ты ещё не мёртв внутри? Тогда в каб. {room}, там это быстро исправят.",
    "Каб. {room}. Надежды умерли ещё на первой паре, но ноги пока работают.",
    "Преподаватель в {room} уже ждёт. Как хищник, только с журналом.",
    "Идёшь в каб. {room}? Оставь надежду, всяк сюда входящий. Ну или хотя бы телефон на беззвучный.",
    "Кабинет {room}. Там тебя никто не ждёт, но все заметят, если не придёшь.",
    "Твоё будущее туманно, зато кабинет известен: {room}. Начни с малого.",
    "В каб. {room} сегодня разбирают чужие ошибки. Твои тоже в очереди.",
    "Старость не радость, а до неё ещё дожить надо. Для начала дойди до каб. {room}.",
    "Каб. {room}. Если там внезапно проверка знаний, то ты узнаешь, сколько их у тебя осталось. Мало.",
    "Все умрут, но не все опоздают на пару. Будь исключением: каб. {room}.",
    "Каб. {room}. Это не квест на выживание, но шансы примерно такие же.",
    "Следующая пара в {room}. Если провалишься — упадёшь не дальше, чем твоя посещаемость.",
    "Пора в {room}. Лучше сидеть на паре, чем лежать на кладбище. Хотя там тише.",
    "Ты как зомби на перемене: ходишь, мычишь, ничего не помнишь. Каб. {room}.",
    "Каб. {room}. Свет в конце тоннеля — это лампа проектора, не пугайся.",
    "Студент — это тот, кто сначала учится, потом работает, потом умирает. Ты пока на первом этапе. Каб. {room}.",
    "В каб. {room} сегодня без паники. Паника была утром, на входе.",
    "Тебе в {room}. Не торопись. Хотя нет, торопись, там уже закрывают дверь.",
    "Если тебе кажется, что хуже уже не будет, помни: впереди каб. {room}.",
    "Следующий кабинет: {room}. Сессия не за горами, а за поворотом. Как и этот кабинет.",
    "Выживает сильнейший. Или тот, кто вовремя дошёл до каб. {room}.",
    "Каб. {room}. Туда не берут тех, кто опоздал. Туда берут тех, кто дошёл. И то не всегда.",
    "Мёртвые не опаздывают. Живые — постоянно. Каб. {room}, поторопись.",
    "Твоя кармическая задолженность растёт, как долг по лабораторным. Для начала закрой хотя бы вход в каб. {room}.",
    "На кладбище тишина, в каб. {room} лекция. Выбор очевиден, но второе дольше.",
    "Преподаватель в {room} сегодня в духе. В каком — выяснишь на месте.",
    "Если не придёшь в каб. {room}, это будет слегка преждевременно... отчислением.",
    "Ты ещё жив после предыдущей пары? Поздравляю. Следующий раунд — каб. {room}.",
    "Каб. {room}. Оценки как нервы: уже почти закончились.",
    "Каб. {room}. Тебя там ждут, как покойника на поминках: все делают вид, что рады, а сами хотят домой.",
    "Каб. {room}. Если упадёшь в обморок от скуки, тебя не откачают. Максимум — отметят в журнале.",
    "Хороший студент — это живой студент. Или хотя бы тот, кто числится живым. Каб. {room}.",
    "Пара в {room}. Бабушки говорили, что учёба сделает из тебя человека. Не уточнили, что от человека останется.",
    "Каб. {room}. Не бойся, смерть не больнее сессии. Просто быстрее.",
    "Твоя душа уже на кладбище, но тело обязано быть в {room}. Тело, подтянись.",
    "Если по дороге в {room} тебя собьёт автобус, пересдача всё равно будет. Считай, что страховка тебя не спасёт.",
    "В {room} сегодня опять будут вскрывать тему. Студентов, к сожалению, не вскрывают, только мозг.",
    "Каб. {room}. Не умирай, пока не сдашь долги. Даже на том свете найдут.",
    "Говорят, что в аду нет пар. Поэтому там и страшно. Каб. {room}.",
    "Преподаватель в {room} видел, как умирали мечты поколений. Твои он тоже запомнит. Заходи.",
    "Каб. {room}. Даже на твоих похоронах найдут того, кто скажет: «а ведь он опоздал на пару».",
    "Каб. {room}. Бежать некуда, позади только отчисление, впереди — тоже, но с красным дипломом по шансам.",
    "Все там будем. В каб. {room} — уже через пять минут.",
    "Пара в {room}. Твой организм жалуется на недосып, но по закону это не смерть. Пока.",
    "Дойти до каб. {room} — маленький подвиг. Не дойти — большая статистика.",
    "Идёшь в {room}? Идёшь на смерть — только без почестей и без печенья.",
    "Каб. {room}. У тебя ещё есть шанс прожить долгую жизнь. Не трать его на опоздание.",
    "Если в каб. {room} вдруг станет страшно, помни: хуже уже было, когда ты открыл электронный журнал.",
    "Каб. {room}. Единственное, что у тебя ещё живо, — совесть. И та на реанимации.",
    "Следующая пара: {room}. Медицина бессильна, диплом тоже. Но ты иди.",
    "Скоро ты поймёшь, что учёба — это медленная смерть мозга. А пока — каб. {room}.",
    "Каб. {room}. Лекции убивают время, время убивает нас. Все честно.",
    "Тебя похоронят в студенческом, а на крышке гроба будет написано «был на паре». Каб. {room}.",
    "Каб. {room}. Умереть можно и после лекции, а вот получить зачёт — нет.",
    "Душа твоя давно в отпуске, а тело всё ещё посещает пары. Каб. {room}.",
    "Каб. {room}. Надежда умирает последней. Но уже мучается.",
    "Если тебе кажется, что за тобой следят, не пугайся: это староста. Он давно ждёт в {room}.",
    "Каб. {room}. Диплом защитить — это как умереть: страшно, но один раз.",
    "У тебя ещё есть мечты? Это ненадолго. Каб. {room}.",
    "Мама верила в тебя. Староста верит в тебя. Журнал не верит. Каб. {room}.",
    "Пара — это маленькая смерть. Только вместо покоя — конспект. Каб. {room}.",
    "Перемена — это передышка перед следующей казнью. Каб. {room}, палач уже на месте.",
    "Твоё место в каб. {room}. Не на подоконнике и не в буфете, хотя там тоже душа отдыхает.",
    "Каб. {room}. Береги нервы, они не восстанавливаются. Как и пересдача.",
    "Всё проходит, и это пройдёт, и эта пара тоже. А сейчас — каб. {room}.",
    "Пока ты тянул время, мир стал на минуту старше. И ты тоже. Каб. {room}.",
    "Каб. {room}. Тут бы сказать «удачи», но мы оба знаем, что дело не в ней.",
]


def _room_text_for(items):
    """[(преподаватель | None, кабинет)] -> «401» или «Иванов — 401; Петров — 205» (если у подгрупп разные)."""
    rooms = []
    for _, r in items:
        if r not in rooms:
            rooms.append(r)
    if len(rooms) == 1:
        return rooms[0]
    return "; ".join(f"{t.split()[0] if t else '?'} — {r}" for t, r in items)


def lesson_room(day, num, changes, rooms):
    """Что известно про урок num в день day: (предмет, кабинет | None) или None, если урока нет/снят."""
    base = SCHEDULE.get(day.weekday(), [])
    plan = base[num - 1] if num <= len(base) else ""
    d = changes.get(num)
    if d:
        old = fmt(d["os"], d["ot"], d["oa"])
        new = fmt(d["ns"], d["nt"], d["na"])
        if new and new != old:  # замена
            if new.lower().startswith("урок снят"):
                return None
            subj = " / ".join(uniq(d["ns"])) or plan
            teach, auds = uniq(d["nt"]), uniq(d["na"])
        else:                    # по расписанию, но данные про преподавателя и кабинет есть в файле
            subj = plan
            teach, auds = uniq(d["nt"]) or uniq(d["ot"]), uniq(d["na"]) or uniq(d["oa"])
        if auds:
            return subj, ", ".join(auds)
        found = [(t, find_room(t, num, rooms)) for t in teach]
        found = [(t, r) for t, r in found if r]
        if found:
            return subj, _room_text_for(found)
        if plan and not (new and new != old):
            sr = subject_room(plan, num, rooms)
            if sr:
                return subj, sr[1]
        return subj, None
    if not plan:
        return None
    sr = subject_room(plan, num, rooms)
    return plan, (sr[1] if sr else None)


FIRST_ROOM_TIME = "08:00"   # во сколько напоминать про кабинет первой пары


def first_lesson(day, changes, rooms):
    """(номер, (предмет, кабинет)) первого не снятого урока дня или (None, None)."""
    for n in sorted(bells_for(day)):
        lr = lesson_room(day, n, changes, rooms)
        if lr:
            return n, lr
    return None, None


def break_triggers(day):
    """{'HH:MM': номер урока, к которому идти}: начало перемены перед уроком (перед уроком 1 перемены нет).
    В четверг перед 6 уроком пишем в начале перемены после информационного часа."""
    b, out = bells_for(day), {}
    if 1 in b:
        out[FIRST_ROOM_TIME] = 1   # утреннее напоминание про кабинет первой пары
    for n in sorted(b):
        if n == 1:
            continue
        if day.weekday() == 3 and n == 6:
            out[INFO_HOUR_THU[1]] = n
        elif n - 1 in b:
            out[b[n - 1][1]] = n
    return out


ROOM_JOKES_PLACE = [   # когда следующая пара не в кабинете с номером, а, например, в спортзале
    "Следующая остановка: {room}. Форму не забыл? Хотя бы совесть.",
    "Перемена кончается, а тебе в другое место — {room}. Беги, пока не стало хуже.",
    "Новая локация: {room}. Квест «успей до звонка» продолжается.",
    "Тебя ждёт {room}. Размяться полезно, особенно после лекций.",
    "Сегодня обойдёмся без парты: {room}.",
    "Пора менять место жительства на ближайшие 45 минут: {room}.",
    "Курс выживания продолжается. Следующая точка: {room}.",
    "Кто не успел, тот опоздал. Кто опоздал, тот отжимается. Место: {room}.",
    "Место: {room}. Здоровье — это когда ничего не болит. Скоро поймёшь, как это редко.",
    "Бегать полезно. Особенно от проблем. А пока — {room}.",
    "Умрёшь здоровым, но не обязательно сегодня. Двигай в {room}.",
    "Сегодня ты в {room}. Если будешь тормозить, станешь героем мемов, а не спорта.",
    "{room}: там быстро поймёшь, что жить — это тоже вид спорта. И ты пока в аутсайдерах.",
    "Сердце бьётся, ноги идут, оценка ждёт. Место: {room}.",
    "Форма, справка, надежда. Хотя бы одно из трёх возьми с собой в {room}.",
    "В {room} тебя ждёт кросс. А потом, возможно, и крест. Шутка. Почти.",
    "Физическое здоровье уходит быстрее, чем деньги в конце месяца. Успей в {room}.",
    "Кто бегает по утрам, тот зря встаёт рано. Но тебе в {room} — и это не обсуждается.",
]


def room_message(n, subj, room, teacher=None):
    """Текст в формате HTML (отправлять с parse_mode="HTML"): номер кабинета выделен жирным."""
    numeric = str(room).strip()[:1].isdigit()
    joke = random.choice(ROOM_JOKES if numeric else ROOM_JOKES_PLACE).format(room=f"<b>{esc_html(room)}</b>")
    where = f"Каб. <b>{esc_html(room)}</b>" if numeric else f"<b>{esc_html(str(room).capitalize())}</b>"
    return f"{joke}\n\n🚪 Урок {n}: {esc_html(subj)}\n\n📍 {where}"


_rooms_done = {"day": "", "keys": set()}
ROOM_LATE_MIN = 2   # если тик таймера пропал, всё равно напишем, пока с начала перемены прошло не больше стольких минут


def room_decision(day, n, changes, rooms):
    """Решение для перемены перед уроком n: (писать?, (предмет, кабинет) следующей пары, (предмет, кабинет) текущей, причина)."""
    if n == 1:  # утро: перемены нет, сравнивать не с чем - просто говорим, где первая пара
        _, nxt = first_lesson(day, changes, rooms)
        if not nxt:
            return False, nxt, None, "занятий нет"
        if not nxt[1]:
            return False, nxt, None, "кабинет первой пары неизвестен"
        return True, nxt, None, "утреннее напоминание о первой паре"
    nxt = lesson_room(day, n, changes, rooms)
    cur = lesson_room(day, n - 1, changes, rooms) if n - 1 in bells_for(day) else None
    if not nxt:
        return False, nxt, cur, "следующего урока нет или он снят"
    if not nxt[1]:
        return False, nxt, cur, "кабинет следующей пары неизвестен"
    if cur and cur[1] and cur[1] == nxt[1]:
        return False, nxt, cur, "кабинет не меняется"
    return True, nxt, cur, "кабинет меняется" if (cur and cur[1]) else "кабинет прошлой пары неизвестен"


async def rooms_job(context: ContextTypes.DEFAULT_TYPE):
    """Раз в минуту: начало перемены - пишем тем, у кого включено, если кабинет следующей пары меняется."""
    now = datetime.now(TZ)
    day = now.date()
    if day.weekday() == 6:
        return
    if DATA["rooms_off"].get("day") == day.isoformat():
        return  # админ выключил кабинеты до 00:00
    cur_min = now.hour * 60 + now.minute
    todo = []
    for hhmm, n in break_triggers(day).items():
        late = cur_min - (int(hhmm[:2]) * 60 + int(hhmm[3:]))
        if 0 <= late <= ROOM_LATE_MIN:
            todo.append(n)
    if not todo:
        return
    due = rooms_subscribers()  # только личка, группы и каналы не получают
    if not due:
        return
    if _rooms_done["day"] != day.isoformat():
        _rooms_done["day"], _rooms_done["keys"] = day.isoformat(), set()
    todo = [n for n in todo if n not in _rooms_done["keys"]]
    if not todo:
        return
    _rooms_done["keys"].update(todo)  # отмечаем заранее: не высылаем дважды
    try:
        _, changes, _, rooms = await asyncio.to_thread(day_data, day)
    except Exception:  # noqa: BLE001
        log.exception("кабинет на перемене: не удалось прочитать файл замен, считаю по расписанию")
        changes, rooms = {}, []  # постоянные кабинеты и расписание всё равно известны
    for n in todo:
        send, nxt, cur, why = room_decision(day, n, changes, rooms)
        log.info("кабинет на перемене, урок %s: %s (%s), получателей %s", n, "пишу" if send else "молчу", why, len(due))
        if send:
            if n == 1:
                n = first_lesson(day, changes, rooms)[0]
            await broadcast(context.bot, room_message(n, nxt[0], nxt[1]), ids=due, parse_mode="HTML")


async def roomcheck_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/roomcheck [дата] - админу: как бот видит кабинеты по перемене, что бы он отправил и почему (диагностика)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    today = datetime.now(TZ).date()
    day, _ = parse_day(" ".join(context.args or []), today)
    day = day or today
    uid = update.effective_user.id
    lines = [f"🔎 Кабинеты на перемене, {day:%d.%m.%Y} ({DAYS[day.weekday()]})",
             f"Принудительно выключено до 00:00: {'да 🚫' if rooms_forced_off() else 'нет'}",
             f"Включено у {len(rooms_subscribers())} чел.; у тебя: {'да' if get_pref(uid)['rooms'] else 'нет'}; "
             f"доступ у тебя: {'есть' if has_access(uid) else 'НЕТ'}"]
    changes, rooms = {}, []
    try:
        item, changes, _, rooms = await asyncio.to_thread(day_data, day)
        if item is None:
            lines.append("Файл замен на этот день: не найден (считаю по расписанию и постоянным кабинетам)")
        else:
            lines.append(f"Файл замен: {item.get('name', '?')}, кабинетов в боковой панели: {len(rooms)}")
    except Exception as e:  # noqa: BLE001
        lines.append(f"Файл замен не прочитался: {e!r}")
    lines.append("")
    for hhmm, n in sorted(break_triggers(day).items()):
        send, nxt, cur, why = room_decision(day, n, changes, rooms)
        c = f"{cur[0]} — {cur[1] or '?'}" if cur else "—"
        x = f"{nxt[0]} — {nxt[1] or '?'}" if nxt else "—"
        lines.append(f"{hhmm} → урок {n}: {'✅ напишу' if send else '⏭ молчу'} ({why})\n    было: {c}\n    станет: {x}")
    await update.message.reply_text("\n".join(lines)[:4000], reply_markup=KEYBOARD)


def _mins(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def _hm(hhmm):
    return hhmm.lstrip("0")


def _where(subj, room):
    """Предмет и кабинет (HTML): номер кабинета жирным."""
    return f"{esc_html(subj)}, " + (room_html(room) if room else "кабинет не указан")


def _rooms_prep(day):
    """Данные дня: файл замен, замены, инфо-час, кабинеты панели, уроки (slots), живые уроки, звонки, число уроков."""
    item, changes, info, rooms = day_data(day)
    b = bells_for(day)
    base = SCHEDULE.get(day.weekday(), [])
    last = max([len(base)] + list(changes))
    slots = {}
    for n in range(1, last + 1):
        d = changes.get(n)
        lr = lesson_room(day, n, changes, rooms)
        if not lr:
            if d and fmt(d["ns"], d["nt"], d["na"]).lower().startswith("урок снят"):
                slots[n] = {"n": n, "cancel": True, "subj": "", "room": None, "replaced": False}
            continue
        new_t = fmt(d["ns"], d["nt"], d["na"]) if d else ""
        replaced = bool(d and new_t and new_t != fmt(d["os"], d["ot"], d["oa"]))
        slots[n] = {"n": n, "cancel": False, "subj": lr[0], "room": lr[1], "replaced": replaced}
    alive = [n for n in sorted(slots) if not slots[n]["cancel"]]
    return item, changes, info, rooms, slots, alive, b, last


def _pair_entries(slots, last):
    """Уроки по парам (1-2, 3-4, ...). Два урока пары с одинаковым предметом и кабинетом идут одной записью,
    с разными кабинетами (или предметами) - отдельными записями по урокам.
    [{'ns': [номера], 'g': урок, 'from': кабинет прошлой записи при смене кабинета | None}]"""
    out, prev = [], None
    for first in range(1, last + 1, 2):
        grp = [slots[n] for n in (first, first + 1) if n in slots]
        if not grp:
            continue
        key = lambda g: (g["cancel"], g["subj"], g["room"], g["replaced"])
        same = len(grp) == 2 and key(grp[0]) == key(grp[1])
        for part in ([grp] if same else [[g] for g in grp]):
            g = part[0]
            changed = prev if (not g["cancel"] and g["room"] and prev and g["room"] != prev) else None
            out.append({"ns": [x["n"] for x in part], "g": g, "from": changed})
            if not g["cancel"]:
                prev = g["room"]
    return out


def rooms_now(day, now=None, compare=False):
    """Коротко (HTML): время, текущая пара и кабинет, следующая пара. Для не сегодняшнего дня - первая пара."""
    now = now or datetime.now(TZ)
    item, changes, info, rooms, slots, alive, b, last = _rooms_prep(day)
    cur_min = now.hour * 60 + now.minute

    def line(n, cur_room):
        sl = slots[n]
        r = f"🚪 {room_html(sl['room'])}" if sl["room"] else "🚪 кабинет не указан"
        return f"{esc_html(sl['subj'])}\n{r}"

    if day != now.date():  # другой день: все пары дня коротко
        out = [f"📅 <b>{DAYS[day.weekday()].capitalize()}, {day:%d.%m}</b>", ""]
        for e in _pair_entries(slots, last):
            ns, g = e["ns"], e["g"]
            label = f"Урок {ns[0]}" if len(ns) == 1 else f"Уроки {ns[0]}–{ns[-1]}"
            if g["cancel"]:
                continue
            r = room_html(g["room"]) if g["room"] else "кабинет не указан"
            out.append(f"{'🔄 ' if g['replaced'] else ''}<b>{label}:</b> {esc_html(g['subj'])}\n🚪 {r}\n")
        if len(out) == 2:
            out.append("Занятий нет")
        if item is None:
            out.append("ℹ️ Файла замен на этот день пока нет: показано по расписанию.")
        return "\n".join(out).rstrip()

    in_lesson = next((n for n in alive if n in b and _mins(b[n][0]) <= cur_min < _mins(b[n][1])), None)
    done = [k for k in alive if k in b and _mins(b[k][1]) <= cur_min]
    coming = [k for k in alive if k in b and _mins(b[k][0]) > cur_min]
    out = [f"🕐 <b>{now:%H:%M}</b>", ""]
    cur_room = None
    if in_lesson:
        left = f" (до {_hm(b[in_lesson][1])}, осталось {_mins(b[in_lesson][1]) - cur_min} мин)" if compare else ""
        out.append(f"<b>Сейчас{left}:</b> {line(in_lesson, None)}")
        cur_room = slots[in_lesson]["room"]
    elif day.weekday() == 3 and _mins(INFO_HOUR_THU[0]) <= cur_min < _mins(INFO_HOUR_THU[1]):
        out.append("<b>Сейчас:</b> информационный час" + (f"\n🚪 {esc_html(info)}" if info else ""))
        cur_room = slots[done[-1]]["room"] if done else None
    elif not coming:
        out.append("Занятия на сегодня закончились 🎉" if done else "Занятий сегодня нет")
        return "\n".join(out)
    else:
        out.append("<b>Сейчас:</b> перемена" if done else "Занятия ещё не начались")
        cur_room = slots[done[-1]]["room"] if done else None
    nxt = next((k for k in coming), None)
    if nxt:
        wait = _mins(b[nxt][0]) - cur_min
        when = f"в {_hm(b[nxt][0])}" + (f", через {wait} мин" if compare and wait >= 0 else "")
        out += ["", f"<b>Дальше</b> ({when}):\n{line(nxt, cur_room)}"]
    elif in_lesson:
        out += ["", "🏁 Это последняя пара на сегодня"]
    return "\n".join(out)


def rooms_view(day, now=None):
    """Кабинеты по парам на день с учётом замен и (для сегодняшнего дня) с привязкой к текущему времени:
    что сейчас, куда идти дальше и меняется ли кабинет. 🔀 - смена кабинета, 🔄 - замена."""
    now = now or datetime.now(TZ)
    item, changes, info, rooms, slots, alive, b, last = _rooms_prep(day)

    def tm(n):
        return f"{_hm(b[n][0])}–{_hm(b[n][1])}" if n in b else ""

    lines = [f"🚪 Кабинеты на {day:%d.%m.%Y} ({DAYS[day.weekday()]}), с учётом замен", ""]

    # --- блок «сейчас» (только для сегодняшнего дня; для других дней - «первая пара»)
    cur_min = now.hour * 60 + now.minute

    def nxt_line(after_n, cur_room, head):
        """Строка про следующую живую пару после урока after_n (или первую, если after_n=None)."""
        m = next((k for k in alive if after_n is None or k > after_n), None)
        if m is None or m not in b:
            return None
        sl = slots[m]
        wait = _mins(b[m][0]) - cur_min if day == now.date() else None
        when = f"в {_hm(b[m][0])}" + (f" (через {wait} мин)" if wait is not None and wait >= 0 else "")
        txt = f"{head} урок {m} {when}\n   {_where(sl['subj'], sl['room'])}"
        return txt

    if day == now.date():
        hh = f"{now:%H:%M}"
        status, want_next, after, cur_room = None, True, None, None
        in_lesson = next((n for n in alive if n in b and _mins(b[n][0]) <= cur_min < _mins(b[n][1])), None)
        done = [k for k in alive if k in b and _mins(b[k][1]) <= cur_min]
        coming = [k for k in alive if k in b and _mins(b[k][0]) > cur_min]
        if in_lesson:
            left = _mins(b[in_lesson][1]) - cur_min
            sl = slots[in_lesson]
            status = (f"📍 Сейчас {hh}: идёт урок {in_lesson} (до {_hm(b[in_lesson][1])}, осталось {left} мин)\n"
                      f"   {_where(sl['subj'], sl['room'])}")
            after, cur_room = in_lesson, sl["room"]
        elif day.weekday() == 3 and _mins(INFO_HOUR_THU[0]) <= cur_min < _mins(INFO_HOUR_THU[1]):
            status = (f"📍 Сейчас {hh}: информационный час (до {_hm(INFO_HOUR_THU[1])})"
                      + (f"\n   {esc_html(info)}" if info else ""))
            after = done[-1] if done else None
            cur_room = slots[after]["room"] if after else None
        elif not coming:
            status = (f"📍 Сейчас {hh}: на сегодня занятия закончились 🎉" if done
                      else f"📍 Сейчас {hh}: занятий сегодня нет")
            want_next = False
        else:
            status = f"📍 Сейчас {hh}: перемена" if done else f"📍 Сейчас {hh}: занятия ещё не начались"
            after = done[-1] if done else None
            cur_room = slots[after]["room"] if after else None
        lines.append(status)
        if want_next:
            nl = nxt_line(after, cur_room, "➡️ Дальше:")
            if nl:
                lines.append(nl)
            elif in_lesson:
                lines.append("🏁 Это последняя пара на сегодня")
        lines.append("")

    # --- по парам: 1-2, 3-4, 5-6, ...; в паре разные кабинеты - показываем уроки отдельно
    info_done = False
    info_line = (f"🕐 Информационный час ({_hm(INFO_HOUR_THU[0])}–{_hm(INFO_HOUR_THU[1])})"
                 + (f": {esc_html(info)}" if info else "") if day.weekday() == 3 else None)
    any_change = False
    for e in _pair_entries(slots, last):
        ns, g = e["ns"], e["g"]
        label = f"Урок {ns[0]}" if len(ns) == 1 else f"Уроки {ns[0]}–{ns[-1]}"
        times = ", ".join(tm(n) for n in ns if tm(n))
        label += f" ({times})" if times else ""
        if info_line and not info_done and ns[0] >= 6:
            lines.append(info_line + "\n")
            info_done = True
        if g["cancel"]:
            continue
        lines.append(f"{'🔄 ' if g['replaced'] else ''}<b>{label}</b>:\n{_where(g['subj'], g['room'])}\n")
    if info_line and not info_done:
        lines.append(info_line)
    if not alive:
        lines.append("Занятий нет.")
    else:
        lines += ["🔄 — замена"]
    if item is None:
        lines.append("ℹ️ Файл замен на этот день пока не найден: показано по расписанию и постоянным кабинетам преподавателей.")
    return "\n".join(lines)


ROOMS_OFF_TEXT = "По технической причине уведомление о кабинетах принудительно выключено. Кабинеты есть в заменах."


def rooms_forced_off() -> bool:
    return DATA["rooms_off"].get("day") == datetime.now(TZ).date().isoformat()


def rooms_subscribers() -> list:
    """Личные чаты, где включено «кабинет на перемене»."""
    return [int(cid) for cid, p in DATA["prefs"].items()
            if p.get("rooms") and cid.lstrip("-").isdigit() and int(cid) > 0]


async def set_rooms_off(bot, off: bool) -> str:
    """Админ: выключить кабинеты на сутки (до 00:00) с уведомлением тем, у кого они включены, или вернуть."""
    if not off:
        DATA["rooms_off"] = {"day": ""}
        save_data()
        return "✅ Уведомления о кабинетах снова работают."
    DATA["rooms_off"] = {"day": datetime.now(TZ).date().isoformat()}
    save_data()
    ids = rooms_subscribers()
    if ids:
        await broadcast(bot, ROOMS_OFF_TEXT, ids=ids)
    return (f"🚫 Уведомления о кабинетах выключены до 00:00. Предупредил {len(ids)} чел., у кого они включены.\n"
            "Вернуть раньше: та же кнопка в /admin или /roomsoff.")


async def roomsoff_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/roomsoff - выключить кабинеты до 00:00 (повторно - вернуть) (только для ADMIN_IDS)."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    await update.message.reply_text(await set_rooms_off(context.bot, not rooms_forced_off()), reply_markup=KEYBOARD)


async def roomtest_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/roomtest [кабинет] - админу: показать, как выглядит сообщение о кабинете на перемене."""
    if not _admin_only(update):
        await update.message.reply_text(not_admin_text(update))
        return
    room = (context.args or ["401"])[0]
    await update.message.reply_text(room_message(3, "Основы автоматики", room), reply_markup=KEYBOARD,
                                    parse_mode="HTML")


# ---------- Замены по фото (только админ) ----------
# Админ присылает боту фото листа с заменами (одно или альбом одного дня, можно «файлом» для лучшего качества).
# Бот читает блок группы через Claude Vision (нужна переменная ANTHROPIC_API_KEY), сравнивает с SCHEDULE
# на нужный день недели и показывает предпросмотр. По кнопке «Разослать»: подписчикам уходят фото и «Пары на дату»
# (в группы и каналы фото не идёт), а расписание на день/на завтра и кнопки бота дальше берут замены из этих данных.
# Дата: без подписи - завтра (в субботу и воскресенье - понедельник); с подписью «19.12», «пн», «сегодня» - как указано.

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
VISION_MODEL = os.environ.get("VISION_MODEL", "claude-sonnet-5-5").strip()   # для самых плохих фото можно claude-opus-5-5
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()   # бесплатный ключ: aistudio.google.com
# Модели Gemini пробуем по очереди (названия у Google часто меняются; если одной нет или кончился лимит - берём следующую).
GEMINI_MODELS = [m for m in [os.environ.get("GEMINI_MODEL", "").strip(), "gemini-3.8-flash", "gemini-3.6-flash",
                             "gemini-3.1-flash-lite", "gemini-2.5-flash"] if m]
VISION_PROVIDER = os.environ.get("VISION_PROVIDER", "auto").strip().lower()   # auto (сначала Gemini, потом Claude) | gemini | claude
PHOTO_CONFIRM = os.environ.get("PHOTO_CONFIRM", "1").lower() not in ("0", "false", "off", "no")  # 0 - рассылать сразу, без предпросмотра
PHOTO_LIMIT = 6        # сколько фото из альбома читаем
ALBUM_WAIT = 2.5       # сколько секунд ждём остальные фото альбома

# Как сокращения на бумажном листе записаны в SCHEDULE (чтобы бот понял, что пара не поменялась).
SUBJECT_ALIASES = {
    "Эл.техника": "Электронная техника",
    "ЦиМТ": "Цифр.и микропр.техника",
    "ЗНиТ от ЧС": "Защ нас. и терр от ЧС",
    "ФКиЗ": "Физ.культ. и здоровье",
    "Дел.коммуник.": "Деловые коммуникации",
    "Осн.теор.надеж": "Осн.теории надежности",
    "Осн.автоматики": "Основы автоматики",
}
_CANON = {_subj_key(s): s for _day in SCHEDULE.values() for s in _day if s}
_CANON.update({_subj_key(k): v for k, v in SUBJECT_ALIASES.items()})


def canon_subject(raw) -> str:
    """Название с листа -> как в SCHEDULE (по списку сокращений, затем по похожести); неизвестное остаётся как есть."""
    raw = " ".join(str(raw).split())
    k = _subj_key(raw)
    if not k:
        return ""
    if k in _CANON:
        return _CANON[k]
    close = difflib.get_close_matches(k, list(_CANON), n=1, cutoff=0.8)
    return _CANON[close[0]] if close else raw


PHOTO_PROMPT = """Это фото бумажного листа «Замены» колледжа (одна страница или несколько страниц одного дня подряд).
Таблица: 1-я колонка — номер группы (три цифры), 2-я — номера уроков, дальше слева направо: НОВЫЙ предмет (замена), узкая колонка аудитории (обычно пустая), преподаватель замены, а потом предмет «по расписанию» и его преподаватель. Правые колонки «по расписанию» часто обрезаны или плохо видны — ИГНОРИРУЙ их.

Найди блок группы «{group}» (внимательно: не 123, не 125, не 224 и т.п.) и перепиши ТОЛЬКО левую часть: новый предмет и преподавателя замены для каждого номера урока этой группы. Ничего не придумывай и не расшифровывай сокращения — переписывай как напечатано.
Правила:
• Знак «√» означает «как выше» — игнорируй его.
• «Урок снят» — урок отменён (cancelled = true, subjects = ["Урок снят"]).
• У одного урока может быть несколько строк (подгруппы): перечисли все предметы и всех преподавателей этого урока сверху вниз.
• Номер урока напечатан напротив первой строки урока; строки без номера относятся к ближайшему номеру выше.
• Если страницы перекрываются, не дублируй уроки.
• Если на листе (обычно справа от таблицы) виден список преподавателей с кабинетами и уроками, например «Окулич А.М. 218 (1-4)», перепиши его в side_rooms, иначе оставь пустым.
• Если на листе напечатана дата замен, укажи её в date_on_sheet (ДД.ММ.ГГГГ), иначе null.
• Если блока группы «{group}» на фото нет, верни group_found = false и lessons = [].

Ответь ТОЛЬКО JSON, без пояснений и без обрамления ```:
{"group_found": true, "date_on_sheet": null,
 "lessons": [{"n": 1, "subjects": ["УиСПИ"], "teachers": ["Окулич А.М."], "rooms": [], "cancelled": false},
             {"n": 7, "subjects": ["Урок снят"], "teachers": [], "rooms": [], "cancelled": true}],
 "side_rooms": [{"teacher": "Окулич А.М.", "lessons": "1-4", "room": "218"}],
 "notes": "что было неразборчиво или сомнительно (или пустая строка)"}"""


def prep_image(raw: bytes) -> bytes:
    """Фото -> JPEG до 2000 px по большей стороне (с учётом поворота из EXIF)."""
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    if max(img.size) > 2000:
        k = 2000 / max(img.size)
        img = img.resize((int(img.width * k), int(img.height * k)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def _parse_reply_json(text: str) -> dict:
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("модель вернула не JSON: " + text[:200])
    return json.loads(text[a:b + 1])


def vision_gemini(images: list) -> dict:
    """Фото -> Gemini (бесплатный ключ из Google AI Studio). Перебирает модели из GEMINI_MODELS."""
    parts = []
    for i, b in enumerate(images, 1):
        parts.append({"text": f"Фото {i} из {len(images)}:"})
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b).decode()}})
    parts.append({"text": PHOTO_PROMPT.replace("{group}", GROUP_CODE)})
    errors = []
    for model in GEMINI_MODELS:
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          headers={"x-goog-api-key": GEMINI_API_KEY, "content-type": "application/json"},
                          json={"contents": [{"parts": parts}],
                                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}},
                          timeout=120)
        if r.status_code == 200:
            cand = (r.json().get("candidates") or [{}])[0]
            text = "".join(x.get("text", "") for x in (cand.get("content") or {}).get("parts", []))
            try:
                data = _parse_reply_json(text)
            except ValueError as e:
                errors.append(f"{model}: {e}")
                continue
            data["_by"] = f"Gemini {model}"
            return data
        errors.append(f"{model}: {r.status_code} {r.text[:150]}")
        if r.status_code in (401, 403) or "API key" in r.text:  # проблема с ключом: другие модели не помогут
            break
    raise RuntimeError("Gemini не прочитал фото: " + "; ".join(errors))


def vision_read(images: list) -> dict:
    """Читает фото тем провайдером, у которого есть ключ: auto - сначала Gemini (бесплатно), при ошибке Claude."""
    order = {"gemini": ["gemini"], "claude": ["claude"]}.get(VISION_PROVIDER, ["gemini", "claude"])
    errors = []
    for name in order:
        if not (GEMINI_API_KEY if name == "gemini" else ANTHROPIC_API_KEY):
            continue
        try:
            return vision_gemini(images) if name == "gemini" else vision_claude(images)
        except Exception as e:  # noqa: BLE001
            log.warning("чтение фото через %s не удалось: %s", name, e)
            errors.append(str(e))
    raise RuntimeError(" | ".join(errors) or "не задан ключ: добавь GEMINI_API_KEY (бесплатно, aistudio.google.com) "
                                              "или ANTHROPIC_API_KEY в Render → Environment")


def vision_claude(images: list) -> dict:
    """Отправляет фото в Claude и возвращает разобранный JSON с уроками группы."""
    if not ANTHROPIC_API_KEY:
        raise RuntimeError("не задана переменная ANTHROPIC_API_KEY (добавь её в Render → Environment)")
    content = []
    for i, b in enumerate(images, 1):
        content.append({"type": "text", "text": f"Фото {i} из {len(images)}:"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.b64encode(b).decode()}})
    content.append({"type": "text", "text": PHOTO_PROMPT.replace("{group}", GROUP_CODE)})
    r = requests.post("https://api.anthropic.com/v1/messages",
                      headers={"x-api-key": ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01",
                               "content-type": "application/json"},
                      json={"model": VISION_MODEL, "max_tokens": 3000,
                            "messages": [{"role": "user", "content": content}]}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"Claude API ответил {r.status_code}: {r.text[:200]}")
    text = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
    data = _parse_reply_json(text)
    data["_by"] = f"Claude {VISION_MODEL}"
    return data


def build_manual(data: dict, day: date) -> dict:
    """Ответ модели -> замены в том же виде, что даёт разбор PDF: {урок: {ns, nt, na, os, ot, oa}}.
    «Было» берём из SCHEDULE на этот день недели: так замену видно, даже если правые колонки на фото не читаются."""
    base = SCHEDULE.get(day.weekday(), [])
    changes = {}
    for it in data.get("lessons") or []:
        try:
            n = int(it.get("n"))
        except (TypeError, ValueError):
            continue
        if not 1 <= n <= 12:
            continue
        plan = base[n - 1] if n <= len(base) else ""
        subj = [str(s) for s in (it.get("subjects") or []) if str(s).strip()]
        teach = uniq([" ".join(str(t).split()) for t in (it.get("teachers") or [])])
        auds = uniq([str(a).strip() for a in (it.get("rooms") or [])])
        if it.get("cancelled") or any(re.match(r"\s*урок\s+снят", s, re.I) for s in subj):
            ns, nt, na = ["Урок снят"], [], []
        else:
            ns, nt, na = uniq([canon_subject(s) for s in subj]), teach, auds
        if not ns:
            continue
        if ns == [plan]:  # пара как по расписанию (в листе только уточнён преподаватель/кабинет)
            changes[n] = {"ns": ns, "nt": nt, "na": na, "os": [plan], "ot": nt, "oa": na}
        else:
            changes[n] = {"ns": ns, "nt": nt, "na": na, "os": [plan] if plan else [], "ot": [], "oa": []}
    rooms = []
    for r in data.get("side_rooms") or []:
        t, room = " ".join(str(r.get("teacher", "")).split()), str(r.get("room", "")).strip()
        lessons = _lesson_set(str(r.get("lessons", "")))
        if not (t and room and lessons):
            continue
        parts = t.split(None, 1)
        rooms.append({"name": _norm(parts[0]), "init": re.sub(r"[^а-яё]", "", _norm(parts[1])) if len(parts) > 1 else "",
                      "disp": t, "lessons": lessons, "room": room})
    return {"changes": changes, "info": None, "rooms": rooms}


def _man_store(man: dict) -> dict:
    return {"changes": {str(n): d for n, d in man["changes"].items()}, "info": man["info"],
            "rooms": [{**r, "lessons": sorted(r["lessons"])} for r in man["rooms"]]}


def manual_changes(day: date):
    """Замены на день, разобранные с фото админа, или None."""
    m = DATA["manual"].get(day.isoformat())
    if not m:
        return None
    return {"changes": {int(k): v for k, v in m["changes"].items()}, "info": m.get("info"),
            "rooms": [{**r, "lessons": set(r["lessons"])} for r in m.get("rooms", [])]}


def day_data(day: date):
    """(источник | None, замены по урокам, инфо-час, кабинеты панели). Сначала фото админа, потом PDF.
    Источник с фото - {"manual": True}, поэтому проверки «item is None» работают как раньше."""
    man = manual_changes(day)
    if man is not None:
        return {"name": "фото листа замен", "manual": True}, man["changes"], man["info"], man["rooms"]
    item = find_pdf(day)
    if item is None:
        return None, {}, None, []
    changes, info, rooms = lessons_of(download(item))
    return item, changes, info, rooms


def reading_text(man: dict, day: date) -> str:
    """Что бот прочитал с фото (по урокам) и что из этого меняется по сравнению с расписанием."""
    rows = []
    for n in sorted(man["changes"]):
        d = man["changes"][n]
        rows.append(f"• Урок {n}: {fmt(d['ns'], d['nt'], d['na'])}")
    diff = lessons_to_lines(man["changes"], man["rooms"], day)
    return ("👁 Прочитано с фото (группа " + GROUP_NAME + "):\n" + ("\n".join(rows) or "• уроков группы на фото нет")
            + "\n\n🔄 Что меняется по сравнению с расписанием:\n" + ("\n".join(diff) or "• ничего, всё по расписанию"))


_albums = {}    # id альбома -> {files, caption, chat}
_pending = {}   # токен кнопок -> разобранные замены, ждущие подтверждения


async def admin_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Фото (или картинка файлом) от админа: собираем альбом и разбираем замены. От остальных - игнор, как раньше."""
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or user.id not in ADMIN_IDS:
        return
    if msg.photo:
        fid = msg.photo[-1].file_id
    elif msg.document and (msg.document.mime_type or "").startswith("image/"):
        fid = msg.document.file_id
    else:
        return
    key = msg.media_group_id or f"s{msg.message_id}"
    a = _albums.setdefault(key, {"files": [], "caption": "", "chat": msg.chat_id})
    a["files"].append((msg.message_id, fid))
    a["caption"] = a["caption"] or (msg.caption or "")
    if not msg.media_group_id or not context.job_queue:
        await process_album(context.bot, key)
        return
    for j in context.job_queue.get_jobs_by_name("album" + key):  # пришло ещё фото альбома: ждём заново
        j.schedule_removal()
    context.job_queue.run_once(album_job, ALBUM_WAIT, data=key, name="album" + key)


async def album_job(context: ContextTypes.DEFAULT_TYPE):
    await process_album(context.bot, context.job.data)


async def process_album(bot, key: str):
    a = _albums.pop(key, None)
    if not a:
        return
    chat = a["chat"]
    files = [f for _, f in sorted(a["files"])][:PHOTO_LIMIT]
    today = datetime.now(TZ).date()
    day, err = parse_day(a["caption"], today)
    if err:
        await _safe_send(bot, chat, err.replace("Пары", "Фото замен"))
        return
    day = day or next_workday(today)  # без подписи: завтра, а если завтра воскресенье - понедельник
    if day.weekday() == 6:
        await _safe_send(bot, chat, "В воскресенье занятий нет 😌 Укажи дату в подписи к фото, например «19.12».")
        return
    when = f"{day:%d.%m.%Y} ({DAYS[day.weekday()]})"
    status = await bot.send_message(chat, f"⏳ Читаю фото ({len(files)} шт.), замены на {when}…")
    try:
        imgs = []
        for fid in files:
            raw = bytes(await (await bot.get_file(fid)).download_as_bytearray())
            imgs.append(await asyncio.to_thread(prep_image, raw))
        data = await asyncio.to_thread(vision_read, imgs)
        man = await asyncio.to_thread(build_manual, data, day)
        preview = await asyncio.to_thread(make_schedule_reply, day, False, True, man)
    except Exception as e:  # noqa: BLE001
        log.exception("не удалось разобрать фото замен")
        try:
            await status.edit_text(f"❌ Не получилось разобрать фото: {e}"[:3900])
        except Exception:  # noqa: BLE001
            pass
        return
    warn = []
    if not data.get("group_found"):
        warn.append(f"⚠️ Группу {GROUP_CODE} на фото не нашёл. Если подтвердишь, у группы будут пары по расписанию без замен. "
                    "Проверь, что на фото страница с этой группой.")
    sheet = str(data.get("date_on_sheet") or "")
    m = re.search(r"(\d{1,2})\.(\d{1,2})", sheet)
    if m and (int(m[1]), int(m[2])) != (day.day, day.month):
        warn.append(f"⚠️ На листе дата {sheet}, а я считаю на {day:%d.%m}. Если дата неверная, пришли фото снова с датой в подписи.")
    if data.get("notes"):
        warn.append("📝 " + str(data["notes"])[:300])
    p = {"day": day, "man": man, "photos": [f for f in files], "t": time.time()}
    if not PHOTO_CONFIRM:
        n = await publish_manual(bot, p, True)
        await status.edit_text((f"✅ Разослано ({n} чел.).\n\n" + preview)[:3900])
        return
    token = secrets.token_hex(4)
    for k in [k for k, v in _pending.items() if time.time() - v["t"] > 3600]:
        _pending.pop(k, None)
    _pending[token] = p
    B = InlineKeyboardButton
    kb = InlineKeyboardMarkup([[B("📤 Рассылка", callback_data=f"ph:s:{token}")],
                               [B("❌ Отмена", callback_data=f"ph:x:{token}")]])
    text = (f"📸 Как я вижу замены на {when}\n" + (f"🤖 Читал: {data['_by']}\n" if data.get("_by") else "") + "\n"
            + reading_text(man, day) + "\n\n"
            + ("\n".join(warn) + "\n\n" if warn else "") + "— — —\n" + preview)
    text += ("\n\nПока не нажмёшь «Рассылка», ничего не сохраняется и не отправляется. "
             "Рассылка: фото и «Пары на дату» получат те, у кого включены уведомления о заменах, остальным придёт короткое "
             "«Есть замены». В группы и каналы ничего не уходит.")
    await status.edit_text(text[:3900], reply_markup=kb)


async def publish_manual(bot, p: dict, send: bool) -> int:
    """Сохраняет замены с фото на день и (если send) рассылает: фото, затем «Пары на дату»; тем, у кого уведомления
    о заменах выключены, - короткое «Есть замены». В группы и каналы ничего не уходит. Возвращает число получателей."""
    day = p["day"]
    DATA["manual"][day.isoformat()] = {**_man_store(p["man"]), "photos": p["photos"], "ts": int(time.time())}
    for k in sorted(DATA["manual"])[:-8]:
        DATA["manual"].pop(k, None)
    save_data()
    if not send:
        return 0
    closed = DATA["access"]["required"]
    recipients = sorted(set(DATA["subs"]) | ADMIN_IDS) if closed else None  # так же, как при рассылке PDF
    caption = f"📅 Замены на {day:%d.%m.%Y} ({DAYS[day.weekday()]}) — группа {GROUP_NAME}"
    await broadcast(bot, None, ids=recipients, imgs=p["photos"], caption=caption)
    await broadcast_hint(bot)
    await send_pairs_after_changes(bot, day, recipients)
    return len([c for c in (DATA["subs"] if recipients is None else recipients) if c > 0])


async def photo_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q.from_user.id not in ADMIN_IDS:
        await q.answer("Только для админа", show_alert=True)
        return
    try:
        _, act, token = q.data.split(":", 2)
    except ValueError:
        await q.answer()
        return
    p = _pending.pop(token, None)
    if p is None:
        await q.answer("Устарело (бот перезапускался или прошёл час). Пришли фото заново.", show_alert=True)
        return
    await q.answer()
    if act == "x":
        await _edit(q, "❌ Отменено: ничего не сохранено и не отправлено.", None)
        return
    send = True
    await _edit(q, "⏳ Отправляю…", None)
    try:
        n = await publish_manual(context.bot, p, send)
    except Exception as e:  # noqa: BLE001
        log.exception("не удалось отправить замены по фото")
        await _edit(q, f"❌ Ошибка при отправке: {e}"[:3900], None)
        return
    day = p["day"]
    if send:
        text = (f"✅ Разослано на {day:%d.%m.%Y} ({DAYS[day.weekday()]}): фото и «Пары на дату» — {n} чел. "
                "Вечернее и утреннее расписание тоже возьмут эти замены.")
    else:
        text = (f"💾 Сохранено на {day:%d.%m.%Y} ({DAYS[day.weekday()]}), без рассылки. "
                "Кнопки «Пары» и «Замены» и расписание по времени уже используют эти замены.")
    await _edit(q, text, None)


# ---------- Шахматы и шашки (мини-приложение Telegram) ----------
# Страница chess_app.html и API живут на том же сервере, что и вебхук (см. serve_with_chess).

CHESS_URL = os.environ.get("CHESS_URL", "").strip()  # если страницу хостите не на Render, а, например, на GitHub Pages
try:  # Plants vs Zombies: папка pvz рядом с bot.py или файл pvz_data.py (распаковывается сам)
    PVZ_DIR = None if (CHESS_IMPORT_ERROR or pvz_web is None) else pvz_web.prepare_site(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pvz"),
                                                                   os.path.join(__import__("tempfile").gettempdir(), "pvz_site"))
except Exception:  # noqa: BLE001
    log.exception("не удалось подготовить файлы Plants vs Zombies")
    PVZ_DIR = None
CHESS_FILE = os.environ.get("CHESS_FILE", "").strip() or os.path.join(os.path.dirname(os.path.abspath(DATA_FILE)), "chess_games.json")


def chess_base_url() -> str:
    """Адрес страницы шахмат; пусто - шахматы не подключены."""
    if CHESS_IMPORT_ERROR:
        return ""
    if CHESS_URL:
        return CHESS_URL
    ext = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    return ext + "/chess" if ext else ""


def chess_url(game_id: str = "") -> str:
    base = chess_base_url()
    params = []
    if game_id:
        params.append("g=" + quote(game_id, safe=""))
    if CHESS_URL:  # страница на другом сайте: говорим ей, где API
        params.append("api=" + quote(os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/"), safe=""))
    return base + (("&" if "?" in base else "?") + "&".join(params) if params else "")


def chess_open_markup(game_id: str = "") -> InlineKeyboardMarkup:
    label = "♟ Открыть партию" if game_id else "♟ Шахматы и шашки"
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, web_app=WebAppInfo(url=chess_url(game_id)))]])


def pvz_url() -> str:
    ext = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    return ext + "/pvz/" if ext and PVZ_DIR else ""


def games_markup() -> InlineKeyboardMarkup:
    """Меню «🎮 Игры»: все мини-игры."""
    rows = []
    if chess_base_url():
        url = chess_url()
        def game(label, kind):
            return InlineKeyboardButton(label, web_app=WebAppInfo(url=url + ("&" if "?" in url else "?") + "game=" + kind))
        rows += [[game("♟ Шахматы", "chess"), game("🔴 Шашки", "checkers")],
                 [game("🌀 Шашхматы", "shashmaty"), game("🚢 Морской бой", "sea")],
                 [game("🔫 Рулетка", "rou"), game("💣 Сапёр", "mines")],
                 [game("🁫 Домино", "domino"), game("🁫 Домино 101", "dom101")],
                 [game("🎲 Одинокая рулетка", "lone"), game("💥 Дробовик", "buck")]]
    if pvz_url():
        rows.append([InlineKeyboardButton("🧟 Plants vs Zombies", web_app=WebAppInfo(url=pvz_url()))])
    rows.append([InlineKeyboardButton("✖️ Закрыть", callback_data="menu:x")])
    return InlineKeyboardMarkup(rows)


async def games_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Кнопка «🎮 Игры» или /games."""
    AWAIT_TIME.pop(update.effective_chat.id, None)
    await update.message.reply_text("🎮 Игры — выбирай:", reply_markup=games_markup())


async def pvz_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not pvz_url():
        await update.message.reply_text("🧟 Plants vs Zombies пока не подключена.")
        return
    await update.message.reply_text("🧟 Plants vs Zombies. Прогресс сохраняется на сервере. Нажми кнопку ниже.",
                                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🧟 Играть", web_app=WebAppInfo(url=pvz_url()))]]))


async def chess_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not chess_base_url():
        await update.message.reply_text("♟ Шахматы и шашки пока не подключены.")
        return
    await update.message.reply_text("♟ Шахматы и шашки: играй с ботом или с другом (ссылка или код приглашения). Нажми кнопку ниже.",
                                    reply_markup=chess_open_markup())


async def serve_with_chess(app):
    """Один веб-сервер (aiohttp) на одном порту: вебхук Telegram + страница шахмат + их API.
    Заменяет app.run_webhook(), который занимал порт целиком."""
    import signal
    port = int(os.environ.get("PORT", 10000))
    secret = hashlib.sha256(("webhook:" + BOT_TOKEN).encode()).hexdigest()  # Telegram будет подписывать им каждый запрос
    allowed = [t for t in Update.ALL_TYPES if t not in ("chat_member", "message_reaction", "message_reaction_count",
                                                        "edited_message", "edited_channel_post")]
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):
            pass

    async def telegram_webhook(request):
        if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != secret:
            return aio_web.Response(status=403)
        try:
            data = await request.json()
        except ValueError:
            return aio_web.Response(status=400)
        await app.update_queue.put(Update.de_json(data, app.bot))
        return aio_web.Response()

    async def root(request):  # keepalive_job и проверка здоровья Render обращаются сюда
        return aio_web.Response(text="ok")

    async def notify(uid, text, game_id):
        await app.bot.send_message(uid, text, reply_markup=chess_open_markup(game_id))

    def access_check(uid):
        if is_banned(uid):
            return "Доступ закрыт."
        return None

    chess = chess_web.ChessService(BOT_TOKEN, check_access=access_check, notify=notify, path=CHESS_FILE,
                                   dev=os.environ.get("CHESS_DEV", "").lower() in ("1", "true", "on", "yes"))
    web_app = aio_web.Application(client_max_size=2 * 1024 * 1024)
    web_app.router.add_post("/" + BOT_TOKEN, telegram_webhook)
    web_app.router.add_get("/", root)
    chess_web.register(web_app, chess, os.path.join(os.path.dirname(os.path.abspath(__file__)), "chess_app.html"))
    register_dz(web_app)
    if PVZ_DIR:
        def pvz_load(uid):
            return DATA["pvz"].get(str(uid))

        def pvz_store(uid, snap):
            DATA["pvz"][str(uid)] = snap
            save_data()      # попадает и в резервную копию на Gist, как остальные данные бота

        pvz_web.register(web_app, chess, PVZ_DIR, pvz_load, pvz_store)

    runner = None
    async with app:
        chess.bot_username = app.bot.username or ""
        await app.start()
        try:
            runner = aio_web.AppRunner(web_app)
            await runner.setup()
            await aio_web.TCPSite(runner, "0.0.0.0", port).start()
            await chess.start()
            hook = f"{os.environ['RENDER_EXTERNAL_URL'].rstrip('/')}/{BOT_TOKEN}"
            for attempt in range(5):
                try:
                    await app.bot.set_webhook(url=hook, allowed_updates=allowed, secret_token=secret)
                    break
                except Exception:  # noqa: BLE001
                    log.exception("не получилось установить вебхук (попытка %s)", attempt + 1)
                    await asyncio.sleep(3 * (attempt + 1))
            else:
                raise RuntimeError("не удалось установить вебхук Telegram")
            log.info("Сервер запущен на порту %s, шахматы: %s", port, chess_base_url() or "выключены")
            await stop.wait()
        finally:
            await chess.stop()
            if runner:
                await runner.cleanup()
            await app.stop()


def main():
    asyncio.set_event_loop(asyncio.new_event_loop())  # нужно для Python 3.14
    if not ADMIN_IDS:
        log.warning("ADMIN_IDS пуст: никто не сможет создавать ключи и пользоваться админ-командами")
    app = Application.builder().token(BOT_TOKEN).concurrent_updates(True).build()
    app.add_handler(TypeHandler(Update, chat_gate), group=-3)         # группы и каналы: бот молчит, только шлёт замены
    app.add_handler(MessageHandler(filters.ALL, antispam), group=-2)  # проверка на спам идёт первой
    app.add_handler(TypeHandler(Update, access_gate), group=-1)        # потом проверка ключа доступа
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler(["chess", "checkers"], chess_cmd))
    app.add_handler(CommandHandler("pvz", pvz_cmd))
    app.add_handler(CommandHandler("subscribe", subscribe_cmd))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CommandHandler("send", send_cmd))
    app.add_handler(CommandHandler("sendall", sendall_cmd))
    app.add_handler(CommandHandler("msg", msg_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("unban", unban_cmd))
    app.add_handler(CommandHandler("banlist", banlist_cmd))
    app.add_handler(CommandHandler(["zapoi", "rest"], rest_cmd))
    app.add_handler(CommandHandler(["zamoff", "zamon", "zamlist"], nozam_cmd))
    app.add_handler(CommandHandler("key", key_cmd))
    app.add_handler(CommandHandler("dzkey", dzkey_cmd))
    app.add_handler(CommandHandler(["dzlist", "dzoff"], dz_admin_cmd))
    app.add_handler(CommandHandler("dz", dz_button))
    app.add_handler(CommandHandler("dzopen", dzopen_cmd))
    app.add_handler(CommandHandler("keys", keys_cmd))
    app.add_handler(CommandHandler(["grantall", "giveall"], grantall_cmd))
    app.add_handler(CommandHandler("unbankey", unbankey_cmd))
    app.add_handler(CommandHandler("delkey", delkey_cmd))
    app.add_handler(CommandHandler("access", access_cmd))
    app.add_handler(CommandHandler("revoke", revoke_cmd))
    app.add_handler(CommandHandler("users", users_cmd))
    app.add_handler(CommandHandler("mykey", mykey_cmd))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("backup", backup_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CommandHandler("site", site_cmd))
    app.add_handler(CommandHandler("roomtest", roomtest_cmd))
    app.add_handler(CommandHandler("roomsoff", roomsoff_cmd))
    app.add_handler(CommandHandler("roomcheck", roomcheck_cmd))
    app.add_handler(CommandHandler("setfile", setfile_cmd))
    app.add_handler(CommandHandler("clearfiles", clearfiles_cmd))
    app.add_handler(CommandHandler("groups", groups_cmd))
    app.add_handler(CommandHandler("testgroups", testgroups_cmd))
    app.add_handler(MessageHandler(filters.Document.ALL & filters.CaptionRegex(r"(?i)^/restore"), restore_cmd))
    app.add_handler(MessageHandler((filters.PHOTO | filters.Document.IMAGE) & filters.ChatType.PRIVATE, admin_photo))  # фото замен от админа
    app.add_handler(CallbackQueryHandler(photo_cb, pattern=r"^ph:"))
    app.add_handler(CallbackQueryHandler(admin_cb, pattern=r"^adm:"))
    app.add_handler(CallbackQueryHandler(notif_cb, pattern=r"^ntf:"))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.ALL, kb_sync), group=1)  # обновить нижние кнопки, если они старые
    app.add_handler(CallbackQueryHandler(menu_cb, pattern=r"^menu:"))
    app.add_handler(CallbackQueryHandler(quick_cb, pattern=r"^qk:"))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\W*быстро\W*$"), quick_button))  # кнопка «⚡ Быстро»
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\W*другое\W*$"), menu_button))  # кнопка «⚙️ Другое»
    app.add_handler(CommandHandler("menu", menu_button))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\W*игры\W*$"), games_button))  # кнопка «🎮 Игры»
    app.add_handler(CommandHandler("games", games_button))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\s*(🔔\s*)?уведомлен"), toggle_sub))
    app.add_handler(MessageHandler(filters.Regex(r"^\s*\d{1,2}(\s*[:.\-]\s*\d{2})?\s*$") & _AwaitTime(), time_input))  # время текстом
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\W*дифзач[её]т\W*$"), dz_button))  # кнопка «📝 Дифзачет»
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\s*пары"), lessons_day))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\s*(📅\s*)?расписан"), schedule_button))
    app.add_handler(CallbackQueryHandler(schedule_cb, pattern=r"^sch:"))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\s*(замен|debug)"), zameny))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\s*(привет|здаров|здравствуй|хай|ку)\b"), talk(GREET)))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\s*(спасибо|благодарю|спс|сяп)"), talk(THANKS)))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^\s*(пока|до свидания|бывай)\b"), talk(BYE)))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, talk(UNKNOWN)))  # всё остальное
    app.add_error_handler(on_error)
    if app.job_queue is None:
        log.warning("JobQueue недоступен: установите python-telegram-bot[job-queue,webhooks]")
    else:
        app.job_queue.run_repeating(watch_job, interval=CHECK_FAST, first=30)
        app.job_queue.run_repeating(keepalive_job, interval=600, first=60)  # не даём Render уснуть
        app.job_queue.run_repeating(rooms_job, interval=60, first=15)  # кабинет на перемене (кому включено)
        app.job_queue.run_repeating(rest_job, interval=60, first=18)  # конец отдыха бота
        app.job_queue.run_repeating(morning_job, interval=60, first=20)  # расписание на день, у каждого своё время
        app.job_queue.run_repeating(evening_job, interval=60, first=25)  # расписание на завтра, у каждого своё время
        app.job_queue.run_repeating(access_job, interval=60, first=45)          # конец доступа по ключу
        app.job_queue.run_daily(backup_job, time=dtime(3, 0, tzinfo=TZ))        # копия данных админам
    if CHESS_IMPORT_ERROR:
        log.warning("Шахматы выключены (%s). Нужны chess_engine.py, checkers_engine.py, chess_web.py, chess_app.html и пакет aiohttp.", CHESS_IMPORT_ERROR)
    else:
        asyncio.run(serve_with_chess(app))
        return
    app.run_webhook(
        listen="0.0.0.0",
        port=int(os.environ.get("PORT", 10000)),
        url_path=BOT_TOKEN,
        webhook_url=f"{os.environ['RENDER_EXTERNAL_URL']}/{BOT_TOKEN}",
        # как стандартный набор Telegram (my_chat_member в нём есть), но задан явно: так добавление в группы точно доходит
        allowed_updates=[t for t in Update.ALL_TYPES if t not in ("chat_member", "message_reaction", "message_reaction_count",
                                                       "edited_message", "edited_channel_post")],
    )


if __name__ == "__main__":
    main()
