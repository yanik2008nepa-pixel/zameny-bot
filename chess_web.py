"""Сервер шахмат и шашек для мини-приложения Telegram: партии, проверка пользователя и HTTP API.

Логика (ChessService) не зависит от aiohttp, а сам aiohttp подключается только в register().
Игра всегда считается на сервере: страница только рисует доску и отправляет ходы.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import random
import secrets
import shutil
import tempfile
import zipfile
import time
from collections import defaultdict
from urllib.parse import parse_qsl

import checkers_engine as dr
import games_extra as gx
import shashmaty_engine as sh
from chess_engine import Board, PROMO_CHARS, choose_move, sq_index, sq_name, uci

log = logging.getLogger("chess")

MAX_ACTIVE_PER_USER = 8
INIT_DATA_MAX_AGE = 2 * 24 * 3600     # сколько суток действует «пропуск» мини-приложения
POLL_SECONDS = 25                      # сколько сервер держит запрос, ожидая хода соперника
NOTIFY_GAP = 45                        # не чаще раза в N секунд напоминаем о ходе в одной партии
LEVEL_NAMES = {1: "Новичок", 2: "Любитель", 3: "Сильный"}
KINDS = ("chess", "checkers", "shashmaty", "sea", "rou", "mines", "domino", "lone", "dom101", "buck")      # какие игры есть в приложении
EXTRA = ("sea", "rou", "mines", "domino", "lone", "dom101", "buck")      # игры без шахматной доски: морской бой, русская рулетка, сапёр (движки в games_extra.py)
# звуки: файл sounds.zip рядом с ботом (mp3). Победителю в конце партии - WIN_SOUND, проигравшему - LOSE_SOUND,
# при вмешательстве Хаоса в Шашхматах - случайный из остальных
SOUNDS_ZIP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds.zip")
SOUND_DIR = os.path.join(tempfile.gettempdir(), "chess_sounds")
WIN_SOUND, LOSE_SOUND = "john-cena-meme-original_1_2.mp3", "ryss.mp3"
SOUND_NAMES: set = set()
CHAOS_SOUNDS: list = []


def load_sounds():
    """Распаковывает sounds.zip во временную папку (оттуда файлы раздаются с поддержкой Range)."""
    if not os.path.isfile(SOUNDS_ZIP):
        return
    try:
        os.makedirs(SOUND_DIR, exist_ok=True)
        names = []
        with zipfile.ZipFile(SOUNDS_ZIP) as z:
            for info in z.infolist():
                n = os.path.basename(info.filename)
                if info.is_dir() or not n.lower().endswith(".mp3"):
                    continue
                dest = os.path.join(SOUND_DIR, n)
                if not os.path.isfile(dest) or os.path.getsize(dest) != info.file_size:
                    with z.open(info) as src, open(dest, "wb") as out:
                        shutil.copyfileobj(src, out)
                names.append(n)
        SOUND_NAMES.clear()
        SOUND_NAMES.update(names)
        CHAOS_SOUNDS[:] = []      # музыки при Хаосе и в конце партии нет: в sounds.zip только звуки револьвера
    except Exception:  # noqa: BLE001
        log.exception("не удалось подготовить звуки")


CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # без похожих символов (0/O, 1/I)
EMOTE_GAP = 10                         # не чаще одной фразы/эмодзи в N секунд от игрока
PHRASES = ["Ты у меня получишь", "Ха-ха-ха", "Ты проиграешь", "И это всё?", "Ну-ну", "Сам напросился", "Ой, как жаль", "Это был твой план?", "Мне даже неловко", "Можешь уже сдаваться", "Учись, пока я жив", "Давай быстрее"]
EMOJIS = ["👍", "💪", "🖕", "👎", "🥴", "🫤", "😳", "😂", "😎", "🤔", "😡", "😭", "🤯", "😏", "🙈", "🔥", "💀", "👏", "🤝", "🤡", "🫡", "🥱", "🎉"]
COMBOS = ["🫵🤡", "💪😎", "😳🫵", "👎🤡", "😂👉", "🔥💪", "💀⚰️", "🤔❓", "👏👏", "🥱💤", "😭🙏", "🎉🏆"]
EMOTES = {f"p{i}": t for i, t in enumerate(PHRASES)}
EMOTES.update({f"e{i}": t for i, t in enumerate(EMOJIS)})
EMOTES.update({f"c{i}": t for i, t in enumerate(COMBOS)})
CAP_LETTER = {1: "p", 2: "n", 3: "b", 4: "r", 5: "q"}   # как называем побитые фигуры
KEEP_OVER = 3 * 24 * 3600              # законченные партии храним 3 суток
KEEP_WAITING = 24 * 3600               # неначатые (ждут друга) - сутки
KEEP_ACTIVE = 14 * 24 * 3600           # начатые, но заброшенные - две недели


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def validate_init_data(init_data: str, bot_token: str, max_age: int = INIT_DATA_MAX_AGE, now=None):
    """Проверяет подпись initData из мини-приложения (как описано в документации Telegram).
    Возвращает словарь пользователя или None."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError:
        return None
    got = pairs.pop("hash", None)
    if not got:
        return None
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    want = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(want, got):
        return None
    try:
        if (now or time.time()) - int(pairs.get("auth_date", "0")) > max_age:
            return None
        user = json.loads(pairs["user"])
        int(user["id"])
    except (KeyError, ValueError, TypeError):
        return None
    return user


def _short_name(user: dict) -> str:
    name = (user.get("first_name") or user.get("username") or "Игрок").strip()
    return (name or "Игрок")[:30]


class Game:
    def __init__(self, gid: str, mode: str, level: int = 2, kind: str = "chess"):
        self.id, self.mode, self.level = gid, mode, level
        self.kind = kind if kind in KINDS else "chess"
        self.white = self.black = None       # {"id": int, "name": str}; у бота id = 0
        self.eng = None                      # движок игр из EXTRA (у них нет шахматной доски)
        if self.kind == "mines":
            self.eng = gx.MinesEngine(level)
        elif self.kind in EXTRA:
            self.eng = gx.ENGINES[self.kind]()
        self.board = self.eng or {"checkers": dr.Board, "shashmaty": sh.Board}.get(self.kind, Board)()
        self.rematch, self.rematch_declined, self.next_id = None, None, None      # рукопожатие реванша (не сохраняется)
        self.chaos, self.chaos_n = None, 0   # последнее вмешательство Хаоса (шашхматы)
        self.moves, self.sans = [], []       # ходы в виде e2e4 (шашки: c3-d4) и в обычной записи (Nf3, c3:e5)
        self.caps = {"w": [], "b": []}       # что забрал каждый: у белых - чёрные фигуры (строчные), у чёрных - белые (заглавные)
        self.status = "waiting"              # waiting | active | over
        self.result = self.reason = None
        self.version = 1
        self.created = self.updated = time.time()
        # временные данные (не сохраняются)
        self.code = ""                       # короткий код приглашения (пока ждём друга)
        self.emote, self.emote_n, self.emote_at = None, 0, {}     # последняя фраза/эмодзи и когда кто слал (не сохраняется)
        self.waiters, self.thinking = [], False
        self.polls, self.last_seen, self.notified = defaultdict(int), {}, {}
        self.lock = asyncio.Lock()

    # --- кто есть кто ---
    def side_of(self, uid: int):
        if self.white and self.white["id"] == uid and uid != 0:
            return 1
        if self.black and self.black["id"] == uid and uid != 0:
            return -1
        return 0

    def player(self, side: int):
        return self.white if side == 1 else self.black

    def bot_side(self) -> int:
        return 1 if self.white and self.white["id"] == 0 else -1 if self.black and self.black["id"] == 0 else 0

    def is_bot_turn(self) -> bool:
        if self.eng is not None:
            if self.status != "active" or self.mode != "bot" or self.eng.outcome():
                return False
            bs = self.bot_side()
            if self.kind == "sea" and self.eng.phase == "setup":
                return bool(bs) and not self.eng.ready[bs]
            return bool(bs) and self.board.turn == bs and getattr(self.eng, "phase", "play") == "play"
        p = self.player(self.board.turn)
        return self.status == "active" and self.mode == "bot" and bool(p) and p["id"] == 0

    def emote_view(self):
        e = self.emote
        return {"n": e["n"], "side": e["side"], "text": e["text"], "age": round(time.time() - e["ts"], 1)} if e else None

    # --- изменения ---
    def bump(self):
        self.version += 1
        self.updated = time.time()
        for fut in self.waiters:
            if not fut.done():
                fut.set_result(None)
        self.waiters.clear()

    def _note_capture(self, m):
        """Запоминает, какие фигуры забирает ход m (вызывать до board.play)."""
        b = self.board
        side = "w" if b.turn == 1 else "b"
        got = []
        if self.kind == "checkers":
            got = ["m" if abs(b.b[sq]) == 1 else "k" for sq in m[1]]
        elif self.kind == "shashmaty":
            got = [sh.LETTER[abs(b.b[sq])].lower() for sq in m[1]]
        else:
            f, t, _ = m
            v = b.b[t]
            if not v and abs(b.b[f]) == 1 and (f ^ t) & 7 and t == b.ep:      # взятие на проходе
                v = -b.b[f]
            if v and abs(v) in CAP_LETTER:
                got = [CAP_LETTER[abs(v)]]
        self.caps[side] += [ch.upper() if side == "b" else ch for ch in got]

    def _push(self, m):
        self._note_capture(m)
        self.sans.append(self.board.san(m))
        self.moves.append(dr.uci(m) if self.kind == "checkers" else self.board.uci(m) if self.kind == "shashmaty" else uci(m))
        self.board.play(m)

    # --- шашхматы: Хаос и пропуски хода записываются в тот же список, чтобы партию можно было воспроизвести ---
    def _do_chaos(self, changes, live=False):
        b = self.board
        info = [{"sq": sh.sq_name(s), "from": sh.LETTER[o], "to": sh.LETTER[n], "side": "w" if b.b[s] > 0 else "b"} for s, o, n in changes]
        self.moves.append("~" + ",".join(f"{sh.sq_name(s)}{sh.LETTER[o]}{sh.LETTER[n]}" for s, o, n in changes))
        self.sans.append("🌀 " + ", ".join(f"{sh.sq_name(s)} {sh.GLYPH[o]}→{sh.GLYPH[n]}" for s, o, n in changes))
        b.apply_chaos(changes)
        self.chaos_n += 1
        # звук выбирает сервер, чтобы оба игрока услышали один и тот же (при воспроизведении партии из файла звука нет)
        self.chaos = {"n": self.chaos_n, "changes": info, "sound": random.choice(CHAOS_SOUNDS) if live and CHAOS_SOUNDS else None}

    def _do_pass(self):
        self.moves.append("pass")
        self.sans.append("пас")
        self.board.pass_turn()

    def _shash_flow(self):
        """После хода: победа, вмешательство Хаоса, автоматический пропуск хода."""
        b = self.board
        for _ in range(8):
            oc = b.outcome()
            if oc:
                self.status, (self.result, self.reason) = "over", oc
                return
            if b.chaos_due():
                ch = b.random_chaos(random)
                if ch:
                    self._do_chaos(ch, live=True)
                else:
                    b.chaos_done = b.ply
            if b.legal_moves():
                return
            if not b.has_moves(-b.turn):
                self.status, self.result, self.reason = "over", "1/2-1/2", "stuck"
                return
            self._do_pass()

    def apply(self, m):
        self._push(m)
        if self.kind == "shashmaty":
            self._shash_flow()
            return
        oc = self.board.outcome()
        if oc:
            self.status, (self.result, self.reason) = "over", oc

    def finish(self, result: str, reason: str):
        self.status, self.result, self.reason = "over", result, reason

    # --- сохранение ---
    def dump(self) -> dict:
        return {"id": self.id, "mode": self.mode, "level": self.level, "kind": self.kind, "code": self.code, "white": self.white, "black": self.black,
                "moves": self.moves, "status": self.status, "result": self.result, "reason": self.reason,
                "version": self.version, "created": self.created, "updated": self.updated,
                "eng": self.eng.dump() if self.eng is not None else None}

    @classmethod
    def load(cls, d: dict) -> "Game":
        g = cls(d["id"], d["mode"], d.get("level", 2), d.get("kind", "chess"))
        g.white, g.black = d.get("white"), d.get("black")
        g.code = d.get("code", "")
        g.status, g.result, g.reason = d["status"], d.get("result"), d.get("reason")
        g.version, g.created, g.updated = d.get("version", 1), d.get("created", time.time()), d.get("updated", time.time())
        if g.kind in EXTRA:
            g.eng = gx.ENGINES[g.kind].load(d["eng"])
            g.board = g.eng
            return g
        for u in d.get("moves", []):
            if g.kind == "shashmaty":
                if u == "pass":
                    g._do_pass()
                elif u.startswith("~"):
                    g._do_chaos([(sh.sq_index(x[:2]), sh.TYPE_OF[x[2]], sh.TYPE_OF[x[3]]) for x in u[1:].split(",")])
                else:
                    path_s, _, promo_s = u.partition("=")
                    m = g.board.find_move([sh.sq_index(x) for x in path_s.split("-")], sh.TYPE_OF[promo_s] if promo_s else 0)
                    if not m:
                        raise ValueError(f"в партии {g.id} невозможный ход {u}")
                    g._push(m)
                continue
            if g.kind == "checkers":
                m = g.board.find_move([dr.sq_index(x) for x in u.split("-")])
            else:
                m = g.board.find_move(sq_index(u[:2]), sq_index(u[2:4]), PROMO_CHARS[u[4]] if len(u) > 4 else 0)
            if not m:
                raise ValueError(f"в партии {g.id} невозможный ход {u}")
            g._push(m)
        return g


class ChessService:
    def __init__(self, bot_token: str, check_access=None, notify=None, path: str = "chess_games.json", dev: bool = False,
                 **_ignored):
        """check_access(uid) -> текст отказа или None; notify(uid, text, game_id) - async-функция отправки сообщения."""
        self.token, self.check_access, self.notify, self.path, self.dev = bot_token, check_access, notify, path, dev
        load_sounds()
        self.bot_username = ""
        self.games: dict = {}
        self._dirty, self._tasks, self._saver = False, set(), None
        self._load()

    # ---------- хранение ----------
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                raw = json.load(fh)
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            log.exception("шахматы: не удалось прочитать %s", self.path)
            return
        for d in raw.get("games", []):
            try:
                g = Game.load(d)
                self.games[g.id] = g
            except Exception:  # noqa: BLE001
                log.exception("шахматы: пропускаю повреждённую партию")
        log.info("шахматы: загружено партий: %d", len(self.games))

    def _save_now(self):
        self._dirty = False
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"games": [g.dump() for g in self.games.values()]}, fh, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            log.exception("шахматы: не удалось сохранить партии")

    async def _saver_loop(self):
        tick = 0
        while True:
            await asyncio.sleep(5)
            tick += 1
            if tick % 720 == 0:
                self._cleanup()
            if self._dirty:
                self._save_now()

    async def start(self):
        self._saver = asyncio.create_task(self._saver_loop())
        for g in self.games.values():     # после перезапуска бот мог не доходить: продолжаем думать
            self._start_bot(g)

    async def stop(self):
        if self._saver:
            self._saver.cancel()
        for g in self.games.values():     # будим ждущие запросы, чтобы сервер остановился сразу, а не через 25 секунд
            for fut in g.waiters:
                if not fut.done():
                    fut.set_result(None)
            g.waiters.clear()
        self._save_now()

    def _spawn(self, coro):
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _cleanup(self):
        now = time.time()
        for gid, g in list(self.games.items()):
            age = now - g.updated
            if (g.status == "over" and age > KEEP_OVER) or (g.status == "waiting" and age > KEEP_WAITING) \
                    or (g.status == "active" and age > KEEP_ACTIVE):
                del self.games[gid]
                self._dirty = True

    def _touch(self, g: Game):
        g.bump()
        self._dirty = True

    # ---------- проверка пользователя ----------
    def auth(self, init_data: str) -> dict:
        user = None
        if self.dev and init_data.startswith("dev:"):        # только для проверки без Telegram (CHESS_DEV=1)
            try:
                _, uid, name = init_data.split(":", 2)
                user = {"id": int(uid), "first_name": name}
            except ValueError:
                user = None
        elif init_data:
            user = validate_init_data(init_data, self.token)
        if not user:
            raise ApiError(401, "Открой шахматы из Telegram (кнопка в боте).")
        if self.check_access:
            refusal = self.check_access(int(user["id"]))
            if refusal:
                raise ApiError(403, refusal)
        return {"id": int(user["id"]), "name": _short_name(user)}

    # ---------- вид партии для игрока ----------
    @staticmethod
    def _rematch_view(g: Game, uid: int):
        if g.status != "over":
            return None
        if g.next_id:
            return {"state": "started", "game": g.next_id}
        if g.rematch:
            return {"state": "waiting" if g.rematch["by"] == uid else "offered"}
        if g.rematch_declined and g.rematch_declined["by"] != uid:
            return {"state": "declined"}
        return {"state": "none"}

    def _view_extra(self, g: Game, uid: int) -> dict:
        you = g.side_of(uid)
        out = {
            "id": g.id, "kind": g.kind, "mode": g.mode, "level": g.level,
            "level_name": (gx.MINE_NAMES if g.kind == "mines" else LEVEL_NAMES).get(g.level, ""),
            "status": g.status, "version": g.version, "fen": "8/8/8/8/8/8/8/8 w", "turn": "w" if g.board.turn == 1 else "b",
            "you": {1: "w", -1: "b", 0: None}[you],
            "white": g.white["name"] if g.white else None, "black": g.black["name"] if g.black else None,
            "legal": {}, "last": None, "check": None, "mn": 0, "moves": [], "caps": {"w": [], "b": []},
            "result": g.result, "reason": g.reason, "thinking": g.thinking,
            "code": g.code if g.status == "waiting" else None, "emote": g.emote_view(),
            "rematch": self._rematch_view(g, uid), "eng": g.eng.view(you) if you else None,
        }
        if g.status == "waiting" and self.bot_username:
            out["invite"] = f"https://t.me/{self.bot_username}?start=chess_{g.id}"
        return out

    def view(self, g: Game, uid: int) -> dict:
        out = self._view(g, uid)
        offer = getattr(g, "draw_by", None)
        out["draw"] = None if g.status != "active" or offer is None else "waiting" if offer == uid else "offered"
        return out

    async def draw(self, user: dict, body: dict) -> dict:
        """Ничья по соглашению: предложить (accept не передан), принять или отклонить."""
        uid = user["id"]
        g = self._member(body.get("id"), uid)
        async with g.lock:
            if g.status != "active" or g.mode == "solo":
                return self.view(g, uid)
            offer, accept, opp = getattr(g, "draw_by", None), body.get("accept"), None
            if g.mode == "bot":
                agreed = random.random() < 0.5
            else:
                agreed = offer not in (None, uid) and accept is not False
                if offer is None and accept is None:
                    opp = g.player(-g.side_of(uid))
            if agreed:
                g.draw_by = None
                g.finish("1/2-1/2", "agreed")
            elif opp:
                g.draw_by = uid
            elif accept is False:
                g.draw_by = None
            self._touch(g)
        if opp:
            await self._notify(g, opp["id"], f"🤝 {user['name']} предлагает ничью.", force=True)
        return self.view(g, uid)

    def _view(self, g: Game, uid: int) -> dict:
        if g.eng is not None:
            return self._view_extra(g, uid)
        b, you = g.board, g.side_of(uid)
        checkers = g.kind in ("checkers", "shashmaty")      # ходы передаём путями клеток
        legal, paths, must_capture = {}, [], False
        if g.status == "active" and you == b.turn and not g.thinking:
            moves = b.legal_moves()
            if g.kind == "shashmaty":
                must_capture = b.must_capture(moves)
            elif checkers:
                must_capture = bool(moves and moves[0][1])
            if checkers:
                for path, _, _ in moves:
                    names = [dr.sq_name(s) for s in path]
                    if names in paths:
                        continue
                    paths.append(names)
                    lst = legal.setdefault(names[0], [])
                    if names[1] not in lst:
                        lst.append(names[1])
            else:
                for f, t, _ in moves:
                    lst = legal.setdefault(sq_name(f), [])
                    if sq_name(t) not in lst:
                        lst.append(sq_name(t))
        last = None
        real = [u for u in g.moves if u != "pass" and not u.startswith("~")]
        if real:
            last = real[-1].partition("=")[0].split("-") if checkers else [g.moves[-1][:2], g.moves[-1][2:4]]
        out = {
            "id": g.id, "kind": g.kind, "mode": g.mode, "level": g.level, "level_name": LEVEL_NAMES.get(g.level, ""),
            "status": g.status, "version": g.version, "fen": b.fen(), "turn": "w" if b.turn == 1 else "b",
            "you": {1: "w", -1: "b", 0: None}[you],
            "white": g.white["name"] if g.white else None, "black": g.black["name"] if g.black else None,
            "legal": legal, "last": last,
            "check": (sq_name(b.king[b.turn]) if b.in_check() else None) if g.kind == "chess" else
                     (sh.sq_name(b.b.index(b.turn * sh.KING)) if g.kind == "shashmaty" and b.in_check() else None),
            "mn": len(real),
            "moves": g.sans, "result": g.result, "reason": g.reason, "thinking": g.thinking,
            "caps": g.caps, "code": g.code if g.status == "waiting" else None, "emote": g.emote_view(),
            "rematch": self._rematch_view(g, uid),
        }
        if checkers:
            out["paths"], out["capture"] = paths, must_capture
        if g.kind == "shashmaty":
            out["chaos"], out["chaos_in"] = g.chaos, b.chaos_in()
        if g.status == "waiting" and self.bot_username:
            out["invite"] = f"https://t.me/{self.bot_username}?start=chess_{g.id}"
        return out

    def _get(self, gid) -> Game:
        g = self.games.get(str(gid or ""))
        if not g:
            raise ApiError(404, "Партия не найдена (возможно, уже удалена).")
        return g

    def _member(self, gid, uid) -> Game:
        g = self._get(gid)
        if not g.side_of(uid):
            raise ApiError(403, "Это чужая партия.")
        return g

    def _active_count(self, uid: int) -> int:
        return sum(1 for g in self.games.values() if g.status != "over" and g.side_of(uid))

    # ---------- действия ----------
    async def new_game(self, user: dict, body: dict) -> dict:
        mode = body.get("mode")
        kind = body.get("kind", "chess")
        if kind not in KINDS:
            raise ApiError(400, "Неизвестная игра.")
        if mode not in (("solo", "pvp") if kind == "mines" else ("bot", "pvp")):
            raise ApiError(400, "Неизвестный режим игры.")
        self._cleanup()
        if self._active_count(user["id"]) >= MAX_ACTIVE_PER_USER:
            raise ApiError(400, "Слишком много незаконченных партий. Закончи или сдай старые.")
        try:
            level = int(body.get("level", 2))
        except (TypeError, ValueError):
            level = 2
        level = level if level in LEVEL_NAMES else 2
        color = body.get("color")
        side = 1 if color == "white" else -1 if color == "black" else secrets.choice((1, -1))
        gid = secrets.token_hex(4)
        while gid in self.games:
            gid = secrets.token_hex(4)
        g = Game(gid, mode, level, kind)
        if mode == "pvp":
            g.code = self._new_code()
        me = {"id": user["id"], "name": user["name"]}
        if side == 1:
            g.white = me
        else:
            g.black = me
        if kind == "lone":
            g.eng.drop = bool(body.get("drop"))
        if mode == "solo":                                  # сапёр в одиночку
            g.white, g.black, g.status = me, None, "active"
            g.black = None
            g.eng._solo = True
        if mode == "bot":
            bot = {"id": 0, "name": "Бот"}
            if side == 1:
                g.black = bot
            else:
                g.white = bot
            g.status = "active"
            if g.kind == "sea":
                g.eng.bot_act(-side, level)                 # бот сразу расставил корабли и готов
        self.games[gid] = g
        self._dirty = True
        self._start_bot(g)
        return self.view(g, user["id"])

    def _new_code(self) -> str:
        used = {x.code for x in self.games.values() if x.code}
        while True:
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
            if code not in used:
                return code

    def _by_code(self, code) -> Game:
        code = "".join(ch for ch in str(code or "").upper() if ch.isalnum())
        for g in self.games.values():
            if g.code and g.code == code and g.status == "waiting":
                return g
        raise ApiError(404, "Партия с таким кодом не найдена или уже началась.")

    async def join(self, user: dict, gid=None, code=None) -> dict:
        g = self._by_code(code) if code else self._get(gid)
        uid = user["id"]
        if g.side_of(uid):
            return self.view(g, uid)           # уже в партии: просто открываем
        if g.mode != "pvp" or g.status != "waiting":
            raise ApiError(409, "В этой партии уже играют двое.")
        me = {"id": uid, "name": user["name"]}
        if g.white is None:
            g.white = me
        else:
            g.black = me
        g.status = "active"
        g.code = ""
        self._touch(g)
        creator = g.white if g.black is me else g.black
        await self._notify(g, creator["id"], f"👤 {user['name']} принял приглашение. Партия началась!", force=True)
        return self.view(g, uid)

    async def state(self, user: dict, gid, version) -> dict:
        g = self._member(gid, user["id"])
        uid = user["id"]
        g.polls[uid] += 1
        try:
            if version == g.version:
                fut = asyncio.get_running_loop().create_future()
                g.waiters.append(fut)
                try:
                    await asyncio.wait_for(fut, POLL_SECONDS)
                except asyncio.TimeoutError:
                    pass
                finally:
                    if fut in g.waiters:
                        g.waiters.remove(fut)
        finally:
            g.polls[uid] -= 1
            g.last_seen[uid] = time.time()
        return self.view(g, uid)

    async def move(self, user: dict, body: dict) -> dict:
        uid = user["id"]
        g = self._member(body.get("id"), uid)
        if g.eng is not None:
            raise ApiError(400, "В этой игре ходы делаются другим способом.")
        f = t = promo = path = None
        try:
            if g.kind in ("checkers", "shashmaty"):
                raw = body.get("path")
                if not isinstance(raw, list) or not 2 <= len(raw) <= 24:
                    raise ValueError("path")
                path = [(sh if g.kind == "shashmaty" else dr).sq_index(x) for x in raw]
                if g.kind == "shashmaty":
                    pl = str(body.get("promo") or "").upper()
                    promo = sh.TYPE_OF[pl] if pl else 0
            else:
                f, t = sq_index(body.get("from")), sq_index(body.get("to"))
                promo_ch = str(body.get("promo") or "").lower()
                promo = PROMO_CHARS[promo_ch] if promo_ch else 0
        except (ValueError, KeyError):
            raise ApiError(400, "Непонятный ход.")
        async with g.lock:
            if g.status != "active":
                raise ApiError(409, "Партия уже закончена." if g.status == "over" else "Ждём соперника.")
            if g.board.turn != g.side_of(uid) or g.thinking:
                raise ApiError(409, "Сейчас не твой ход.")
            if g.kind == "checkers":
                m = g.board.find_move(path)
            elif g.kind == "shashmaty":
                m = g.board.find_move(path, promo)
            else:
                m = g.board.find_move(f, t, promo)
                if not m and promo:                          # лишнее поле promo у обычного хода - игнорируем
                    m = g.board.find_move(f, t, 0)
                if not m and not promo:                      # пешка дошла до края без выбора - ставим ферзя
                    m = g.board.find_move(f, t, 5)
            if not m:
                raise ApiError(400, "Так ходить нельзя.")
            g.apply(m)
            self._touch(g)
            opp = g.player(g.board.turn)
        if g.mode == "pvp":
            if g.status == "over":
                await self._notify(g, opp["id"], "🏁 " + self.result_text(g, opp["id"]), force=True)
            else:
                await self._notify(g, opp["id"], f"♟ {user['name']} сходил ({g.sans[-1]}). Твой ход!")
        else:
            self._start_bot(g)
        return self.view(g, uid)

    async def act(self, user: dict, body: dict) -> dict:
        """Действие в морском бое, русской рулетке и сапёре (выстрел, «готов», нажатие на клетку...)."""
        uid = user["id"]
        g = self._member(body.get("id"), uid)
        a = body.get("a")
        if g.eng is None or not isinstance(a, dict):
            raise ApiError(400, "Непонятное действие.")
        async with g.lock:
            if g.status != "active":
                raise ApiError(409, "Партия уже закончена." if g.status == "over" else "Ждём соперника.")
            side = g.side_of(uid)
            try:
                g.eng.act(side, a)
            except gx.GameError as e:
                raise ApiError(409, str(e))
            oc = g.eng.outcome()
            if oc:
                g.finish(*oc)
            self._touch(g)
            opp = g.player(-side)
        if g.mode == "pvp" and opp:
            if g.status == "over":
                await self._notify(g, opp["id"], "🏁 " + self.result_text(g, opp["id"]), force=True)
            elif g.kind != "mines" and g.board.turn == -side and getattr(g.eng, "phase", "play") == "play":
                await self._notify(g, opp["id"], f"{ {'sea': '🎯', 'domino': '🁫'}.get(g.kind, '🔫') } {user['name']} сходил. Твой ход!")
        else:
            self._start_bot(g)
        return self.view(g, uid)

    async def emote(self, user: dict, body: dict) -> dict:
        uid = user["id"]
        g = self._member(body.get("id"), uid)
        key = str(body.get("e") or "")
        if key not in EMOTES:
            raise ApiError(400, "Неизвестная фраза.")
        if g.status != "active":
            raise ApiError(409, "Писать можно во время партии.")
        now, side = time.time(), g.side_of(uid)
        wait = EMOTE_GAP - (now - g.emote_at.get(uid, 0))
        if wait > 0:
            raise ApiError(429, f"Подожди ещё {int(wait) + 1} с.")
        g.emote_at[uid] = now
        g.emote_n += 1
        g.emote = {"n": g.emote_n, "side": "w" if side == 1 else "b", "text": EMOTES[key], "ts": now}
        g.bump()
        if g.mode == "bot":
            self._spawn(self._bot_reply(g))
        return self.view(g, uid)

    async def _bot_reply(self, g: Game):
        if random.random() > 0.5:
            return
        await asyncio.sleep(1.0 + random.random() * 1.5)
        if g.status != "active":
            return
        bot_side = "w" if g.white and g.white["id"] == 0 else "b"
        g.emote_n += 1
        g.emote = {"n": g.emote_n, "side": bot_side, "ts": time.time(),
                   "text": random.choice(["👍", "😳", "Ха-ха-ха", "Хороший ход!", "🫵🤡", "💪", "Ой...", "🥴"])}
        g.bump()

    async def resign(self, user: dict, gid) -> dict:
        uid = user["id"]
        g = self._member(gid, uid)
        async with g.lock:
            if g.status == "waiting":                     # приглашение отменяем: удаляем партию совсем
                self.games.pop(g.id, None)
                self._dirty = True
                g.status = "over"
                g.bump()
                return {"deleted": True}
            if g.status != "active":
                raise ApiError(409, "Партия уже закончена.")
            side = g.side_of(uid)
            g.finish("0-1" if side == 1 else "1-0", "resign")
            self._touch(g)
        if g.mode == "pvp":
            opp = g.player(-side)
            await self._notify(g, opp["id"], f"🏳️ {user['name']} сдался. Ты победил!", force=True)
        return self.view(g, uid)

    def _make_rematch(self, old: Game) -> Game:
        g = Game(secrets.token_hex(4), old.mode, old.level, old.kind)
        if old.kind == "lone":
            g.eng.drop = old.eng.drop
        if old.mode == "solo":
            g.white, g.status = old.white, "active"
            g.eng._solo = True
        else:
            g.white, g.black = old.black, old.white           # меняем цвета
            g.status = "active"
            if g.kind == "sea" and old.mode == "bot":
                g.eng.bot_act(g.bot_side(), g.level)
        self.games[g.id] = g
        self._dirty = True
        old.next_id, old.rematch, old.rematch_declined = g.id, None, None
        old.bump()
        return g

    async def rematch(self, user: dict, gid) -> dict:
        """Просьба о реванше. С ботом и в одиночку - сразу новая партия; с человеком - предложение, которое второй принимает или отклоняет."""
        uid = user["id"]
        old = self._member(gid, uid)
        async with old.lock:
            if old.status != "over":
                raise ApiError(409, "Сначала закончи эту партию.")
            if old.next_id:                                      # повторное нажатие: новая партия уже создана
                return self.view(old, uid)
            if old.mode != "pvp":
                if self._active_count(uid) >= MAX_ACTIVE_PER_USER:
                    raise ApiError(400, "Слишком много незаконченных партий.")
                g = self._make_rematch(old)
                self._start_bot(g)
                return self.view(old, uid)
            opp = old.player(-old.side_of(uid))
            if old.rematch and old.rematch["by"] != uid:         # соперник уже предложил - это согласие
                g = self._make_rematch(old)
                self._dirty = True
                return self.view(old, uid)
            if not old.rematch:
                old.rematch, old.rematch_declined = {"by": uid, "ts": time.time()}, None
                old.bump()
                notify = True
            else:
                notify = False                                   # моё предложение уже висит
        if notify and opp:
            await self._notify(old, opp["id"], f"🔁 {user['name']} предлагает реванш.", force=True)
        return self.view(old, uid)

    async def rematch_answer(self, user: dict, body: dict) -> dict:
        """Ответ на предложение реванша: accept=True - принять, False - отказаться (или отменить своё предложение / уйти из комнаты)."""
        uid = user["id"]
        old = self._member(body.get("id"), uid)
        async with old.lock:
            if old.status != "over" or old.next_id or not old.rematch:
                return self.view(old, uid)
            mine_offer = old.rematch["by"] == uid
            if body.get("accept") and not mine_offer:
                self._make_rematch(old)
            else:
                old.rematch = None
                old.rematch_declined = None if mine_offer else {"by": uid, "ts": time.time()}
                old.bump()
        return self.view(old, uid)

    def mine(self, user: dict) -> list:
        uid = user["id"]
        out = []
        for g in sorted(self.games.values(), key=lambda x: -x.updated):
            side = g.side_of(uid)
            if not side or g.status == "over":
                continue
            opp = g.player(-side)
            out.append({"id": g.id, "kind": g.kind, "mode": g.mode, "level_name": LEVEL_NAMES.get(g.level, ""),
                        "opponent": opp["name"] if opp else None, "status": g.status,
                        "my_turn": g.status == "active" and (g.kind == "mines" or g.board.turn == side), "color": "w" if side == 1 else "b"})
        return out

    # ---------- бот и уведомления ----------
    def _start_bot(self, g: Game):
        if g.is_bot_turn() and not g.thinking:
            g.thinking = True
            self._spawn(self._bot_turn(g))

    async def _bot_turn_extra(self, g: Game):
        """Бот в морском бою и рулетке: делает выстрел за выстрелом, пока ход у него (после каждого - обновление для игрока)."""
        try:
            for _ in range(80):
                await asyncio.sleep({"sea": 2.2, "buck": 4.6, "rou": 4.8, "lone": 4.8}.get(g.kind, 2.8))
                async with g.lock:
                    if not g.is_bot_turn():
                        break
                    side = g.bot_side()
                    try:
                        g.eng.bot_act(side, g.level)
                    except gx.GameError:
                        log.exception("бот: недопустимое действие")
                        break
                    oc = g.eng.outcome()
                    if oc:
                        g.finish(*oc)
                    self._touch(g)
                    if g.status != "active" or g.board.turn != side:
                        break
        finally:
            g.thinking = False
            self._touch(g)

    async def _bot_turn(self, g: Game):
        if g.eng is not None:
            return await self._bot_turn_extra(g)
        try:
            await asyncio.sleep(1.3)
            m = None
            try:
                chooser = {"checkers": dr.choose_move, "shashmaty": sh.choose_move}.get(g.kind, choose_move)
                m = await asyncio.to_thread(chooser, g.board.copy(), g.level)
            except Exception:  # noqa: BLE001
                log.exception("шахматы: ошибка поиска хода")
            async with g.lock:
                if g.is_bot_turn():
                    if m is None or m not in g.board.legal_moves():
                        legal = g.board.legal_moves()
                        m = legal[0] if legal else None
                    if m:
                        g.apply(m)
        finally:
            g.thinking = False
            self._touch(g)

    @staticmethod
    def result_text(g: Game, uid: int) -> str:
        side = g.side_of(uid)
        won = (g.result == "1-0" and side == 1) or (g.result == "0-1" and side == -1)
        draw = g.result == "1/2-1/2"
        if g.reason == "checkmate":
            return "Мат! Ты победил 🎉" if won else "Мат. Ты проиграл."
        if g.reason == "resign":
            return "Соперник сдался. Ты победил 🎉" if won else "Ты сдался."
        if g.reason == "nomoves":
            return "У соперника не осталось ходов. Ты победил 🎉" if won else "У тебя не осталось ходов. Ты проиграл."
        if g.reason == "fleet":
            return "Все корабли соперника потоплены. Ты победил 🎉" if won else "Твой флот потоплен. Ты проиграл."
        if g.reason == "hp":
            return "Соперник выбыл. Ты победил 🎉" if won else "У тебя не осталось HP. Ты проиграл."
        if g.reason in ("cleared", "mines", "time", "opened", "domino", "fish", "match", "buck") and not draw:
            return "Ты победил 🎉" if won else "Ты проиграл."
        if g.reason == "boom":
            return "Ты подорвался на мине."
        if g.reason == "kingdead":
            return "Король соперника уничтожен. Ты победил 🎉" if won else "Твой король уничтожен. Ты проиграл."
        if g.reason == "wipeout":
            return "Все фигуры соперника уничтожены. Ты победил 🎉" if won else "Все твои фигуры уничтожены. Ты проиграл."
        names = {"stuck": "ни у кого нет ходов", "noprogress": "слишком долго без взятий", "stalemate": "пат", "insufficient": "не хватает фигур для мата",
                 "fifty": "правило 50 ходов", "repetition": "троекратное повторение",
                 "kings15": "15 ходов одними дамками"}
        return "Ничья: " + names.get(g.reason, "") if draw else ""

    async def _notify(self, g: Game, uid: int, text: str, force: bool = False):
        """Пишем человеку в Telegram, только если он сейчас не смотрит партию и мы не писали ему только что."""
        if not self.notify or not uid:
            return
        now = time.time()
        if g.polls.get(uid) or now - g.last_seen.get(uid, 0) < 8:
            return
        if not force and now - g.notified.get(uid, 0) < NOTIFY_GAP:
            return
        g.notified[uid] = now
        try:
            await self.notify(uid, text, g.id)
        except Exception:  # noqa: BLE001
            log.exception("шахматы: не удалось отправить уведомление")


# ---------- HTTP (aiohttp) ----------

def register(app, service: ChessService, html_path: str):
    """Добавляет в приложение aiohttp страницу /chess (шахматы и шашки) и API /api/chess/*."""
    from aiohttp import web

    @web.middleware
    async def api_middleware(request, handler):
        is_api = request.path.startswith("/api/chess")
        try:
            resp = await handler(request)
        except ApiError as e:
            resp = web.json_response({"error": e.message}, status=e.status)
        except web.HTTPException:
            raise
        except (ValueError, TypeError, KeyError):
            resp = web.json_response({"error": "Неправильный запрос."}, status=400)
        except Exception:  # noqa: BLE001
            log.exception("шахматы: ошибка API")
            resp = web.json_response({"error": "Ошибка сервера. Попробуй ещё раз."}, status=500)
        if is_api:     # страница может лежать на другом сайте (например, GitHub Pages)
            resp.headers["Access-Control-Allow-Origin"] = "*"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Init-Data"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            resp.headers["Cache-Control"] = "no-store"
        return resp

    app.middlewares.append(api_middleware)

    def user_of(request) -> dict:
        return service.auth(request.headers.get("X-Init-Data", ""))

    async def body_of(request) -> dict:
        data = await request.json()
        if not isinstance(data, dict):
            raise ApiError(400, "Неправильный запрос.")
        return data

    async def page(request):
        resp = web.FileResponse(html_path)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    async def preflight(request):
        return web.Response(status=204)

    async def h_new(request):
        return web.json_response({"game": await service.new_game(user_of(request), await body_of(request))})

    async def h_join(request):
        body = await body_of(request)
        return web.json_response({"game": await service.join(user_of(request), body.get("id"), body.get("code"))})

    async def h_state(request):
        try:
            version = int(request.query.get("v", "-1"))
        except ValueError:
            version = -1
        return web.json_response({"game": await service.state(user_of(request), request.query.get("id"), version)})

    async def h_move(request):
        return web.json_response({"game": await service.move(user_of(request), await body_of(request))})

    async def h_resign(request):
        res = await service.resign(user_of(request), (await body_of(request)).get("id"))
        return web.json_response(res if "deleted" in res else {"game": res})

    async def h_rematch(request):
        return web.json_response({"game": await service.rematch(user_of(request), (await body_of(request)).get("id"))})

    async def h_mine(request):
        return web.json_response({"games": service.mine(user_of(request))})

    async def h_draw(request):
        return web.json_response({"game": await service.draw(user_of(request), await body_of(request))})

    async def h_act(request):
        return web.json_response({"game": await service.act(user_of(request), await body_of(request))})

    async def h_rematch_answer(request):
        return web.json_response({"game": await service.rematch_answer(user_of(request), await body_of(request))})

    async def h_snd(request):
        name = request.match_info["name"]
        if name not in SOUND_NAMES:
            raise web.HTTPNotFound()
        return web.FileResponse(os.path.join(SOUND_DIR, name), headers={"Cache-Control": "public, max-age=604800"})

    async def h_emote(request):
        return web.json_response({"game": await service.emote(user_of(request), await body_of(request))})

    app.router.add_get("/chess", page)
    app.router.add_get("/chess/", page)
    app.router.add_route("OPTIONS", "/api/chess/{tail:.*}", preflight)
    app.router.add_post("/api/chess/new", h_new)
    app.router.add_post("/api/chess/join", h_join)
    app.router.add_get("/api/chess/state", h_state)
    app.router.add_post("/api/chess/move", h_move)
    app.router.add_post("/api/chess/resign", h_resign)
    app.router.add_post("/api/chess/rematch", h_rematch)
    app.router.add_get("/api/chess/mine", h_mine)
    app.router.add_post("/api/chess/emote", h_emote)
    app.router.add_post("/api/chess/act", h_act)
    app.router.add_post("/api/chess/draw", h_draw)
    async def h_js(request):
        return web.FileResponse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "roulette.js"), headers={"Cache-Control": "no-cache"})

    app.router.add_get("/chess/roulette.js", h_js)
    async def h_games(request):
        return web.FileResponse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "games.js"), headers={"Cache-Control": "no-cache"})

    app.router.add_get("/chess/games.js", h_games)
    async def h_bs(request):
        return web.FileResponse(os.path.join(os.path.dirname(os.path.abspath(__file__)), request.path.rsplit("/", 1)[1]), headers={"Cache-Control": "no-cache"})

    app.router.add_get("/chess/bs.js", h_bs)
    app.router.add_get("/chess/bsassets.js", h_bs)
    app.router.add_post("/api/chess/rematch/answer", h_rematch_answer)
    app.router.add_get("/chess/snd/{name}", h_snd)
