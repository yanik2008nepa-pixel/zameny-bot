"""Новые игры: морской бой, русская рулетка и сапёр. Только стандартная библиотека Python.

У каждой игры есть «движок» с одинаковым набором методов, чтобы сервер (chess_web.py) работал с ними одинаково:
  turn           - чей ход (1 - первый игрок, -1 - второй); у сапёра не используется
  act(side, a)   - действие игрока (словарь от клиента); при неправильном действии бросает GameError
  bot_act(side, level) - действие бота (морской бой, рулетка)
  outcome()      - None, пока партия идёт, иначе (результат, причина): "1-0" / "0-1" / "1/2-1/2"
  view(side)     - то, что видит игрок (чужие корабли, мины и т.п. скрыты)
  dump() / load(d) - сохранение в JSON и загрузка
"""
import random
import time


class GameError(Exception):
    """Недопустимое действие игрока (показываем текст в приложении)."""


def _k(d):          # JSON хранит ключи строками: 1/-1 <-> "1"/"-1"
    return {str(k): v for k, v in d.items()}


def _unk(d):
    return {int(k): v for k, v in d.items()}


# =====================================================================
#                              МОРСКОЙ БОЙ
# =====================================================================
SIZE = 10
FLEET = (4, 3, 3, 2, 2, 2, 1, 1, 1, 1)
# значения в сетке выстрелов: 0 - не стреляли, 1 - промах, 2 - попадание, 3 - корабль уничтожен


def _neighbors(x, y):
    for nx in range(x - 1, x + 2):
        for ny in range(y - 1, y + 2):
            if 0 <= nx < SIZE and 0 <= ny < SIZE and (nx, ny) != (x, y):
                yield nx, ny


def random_fleet(rng=random):
    """Случайная допустимая расстановка: сетка 64 клетки (0 - вода, 1..6 - номер корабля). Корабли не касаются даже по диагонали."""
    for _ in range(2000):
        grid = [0] * (SIZE * SIZE)
        ok = True
        for sid, length in enumerate(FLEET, 1):
            placed = False
            for _t in range(300):
                horiz = rng.random() < 0.5
                x = rng.randrange(SIZE - (length if horiz else 1) + 1)
                y = rng.randrange(SIZE - (1 if horiz else length) + 1)
                cells = [(x + i, y) if horiz else (x, y + i) for i in range(length)]
                if all(grid[ny * SIZE + nx] == 0 for cx, cy in cells for nx in range(cx - 1, cx + 2) for ny in range(cy - 1, cy + 2)
                       if 0 <= nx < SIZE and 0 <= ny < SIZE):
                    for cx, cy in cells:
                        grid[cy * SIZE + cx] = sid
                    placed = True
                    break
            if not placed:
                ok = False
                break
        if ok:
            return grid
    raise RuntimeError("не удалось расставить корабли")


def valid_fleet(g) -> bool:
    """Расстановка игрока: все корабли на месте, прямые, не касаются друг друга даже углами."""
    if not isinstance(g, list) or len(g) != SIZE * SIZE or any(type(v) is not int or not 0 <= v <= len(FLEET) for v in g):
        return False
    for sid, length in enumerate(FLEET, 1):
        cells = [i for i, v in enumerate(g) if v == sid]
        if len(cells) != length:
            return False
        step = 1 if cells[-1] // SIZE == cells[0] // SIZE else SIZE
        if cells != [cells[0] + step * k for k in range(length)]:
            return False
        for c in cells:
            if any(g[ny * SIZE + nx] not in (0, sid) for nx, ny in _neighbors(c % SIZE, c // SIZE)):
                return False
    return True


class SeaEngine:
    kind = "sea"

    def __init__(self, rng=random):
        self.rng = rng
        self.turn = 1
        self.phase = "setup"                  # setup (расстановка) | play | over
        self.ships = {1: random_fleet(rng), -1: random_fleet(rng)}
        self.ready = {1: False, -1: False}
        self.shots = {1: [0] * (SIZE * SIZE), -1: [0] * (SIZE * SIZE)}      # shots[s] - выстрелы игрока s по полю соперника
        self.stat = {1: {"hit": 0, "miss": 0}, -1: {"hit": 0, "miss": 0}}
        self.winner = 0
        self.n = 0                            # номер последнего выстрела
        self.last = None
        self.turn_at = time.time()

    # --- вспомогательное ---
    def _cells(self, side, sid):
        return [i for i, v in enumerate(self.ships[side]) if v == sid]

    def _sunk(self, owner, sid) -> bool:
        return all(self.shots[-owner][c] >= 2 for c in self._cells(owner, sid))

    def remaining(self, owner) -> int:
        return sum(1 for sid in range(1, len(FLEET) + 1) if not self._sunk(owner, sid))

    def sunk_lengths(self, owner):
        return sorted((len(self._cells(owner, sid)) for sid in range(1, len(FLEET) + 1) if self._sunk(owner, sid)), reverse=True)

    # --- действия ---
    def act(self, side, a):
        t = a.get("t")
        if self.phase == "over":
            raise GameError("Партия уже закончена.")
        if t == "shuffle":
            if self.phase != "setup" or self.ready[side]:
                raise GameError("Расстановку уже нельзя менять.")
            self.ships[side] = random_fleet(self.rng)
        elif t == "place":
            if self.phase != "setup" or self.ready[side]:
                raise GameError("Расстановку уже нельзя менять.")
            if not valid_fleet(a.get("ships")):
                raise GameError("Так корабли расставить нельзя.")
            self.ships[side] = list(a["ships"])
        elif t == "ready":
            if self.phase != "setup":
                raise GameError("Партия уже идёт.")
            self.ready[side] = True
            if all(self.ready.values()):
                self.phase, self.turn, self.turn_at = "play", 1, time.time()
        elif t == "shoot":
            self._shoot(side, a)
        else:
            raise GameError("Неизвестное действие.")

    def _shoot(self, side, a):
        if self.phase != "play":
            raise GameError("Ждём, пока оба игрока будут готовы.")
        if self.turn != side:
            raise GameError("Сейчас не твой ход.")
        try:
            x, y = int(a.get("x")), int(a.get("y"))
        except (TypeError, ValueError):
            raise GameError("Непонятная клетка.")
        if not (0 <= x < SIZE and 0 <= y < SIZE):
            raise GameError("Непонятная клетка.")
        i = y * SIZE + x
        mine, enemy = self.shots[side], -side
        if mine[i]:
            raise GameError("Сюда уже стреляли.")
        sid = self.ships[enemy][i]
        length = 0
        if sid == 0:
            mine[i] = 1
            self.stat[side]["miss"] += 1
            res = "miss"
            self.turn = enemy
        else:
            mine[i] = 2
            self.stat[side]["hit"] += 1
            res = "hit"
            cells = self._cells(enemy, sid)
            if all(mine[c] >= 2 for c in cells):         # корабль уничтожен: помечаем его и клетки вокруг
                res, length = "sunk", len(cells)
                for c in cells:
                    mine[c] = 3
                for c in cells:
                    for nx, ny in _neighbors(c % SIZE, c // SIZE):
                        if mine[ny * SIZE + nx] == 0:
                            mine[ny * SIZE + nx] = 1
                if self.remaining(enemy) == 0:
                    self.phase, self.winner = "over", side
        self.n += 1
        self.last = {"n": self.n, "by": side, "x": x, "y": y, "res": res, "len": length}
        self.turn_at = time.time()

    def outcome(self):
        if self.phase == "over":
            return ("1-0" if self.winner == 1 else "0-1"), "fleet"
        return None

    # --- бот ---
    def bot_act(self, side, level=2):
        if self.phase == "setup":
            self.ready[side] = True
            if all(self.ready.values()):
                self.phase, self.turn, self.turn_at = "play", 1, time.time()
            return
        x, y = self._bot_pick(side, level)
        self.act(side, {"t": "shoot", "x": x, "y": y})

    def _bot_pick(self, side, level):
        shots, rng = self.shots[side], self.rng
        free = [i for i in range(SIZE * SIZE) if shots[i] == 0]
        hits = [i for i in range(SIZE * SIZE) if shots[i] == 2]
        if level == 1:
            i = rng.choice(free)
        elif level == 2:
            i = self._target(shots, hits, free) if hits else None
            if i is None:
                par = [c for c in free if (c % SIZE + c // SIZE) % 2 == 0]
                i = rng.choice(par or free)
        else:
            i = self._density(side, shots, hits, free)
        return i % SIZE, i // SIZE

    def _target(self, shots, hits, free):
        """Добиваем раненый корабль: сначала вдоль найденной линии, иначе соседние клетки."""
        rng = self.rng
        cand = []
        for h in hits:
            x, y = h % SIZE, h // SIZE
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < SIZE and 0 <= ny < SIZE and shots[ny * SIZE + nx] == 0:
                    line = 0 <= x - dx < SIZE and 0 <= y - dy < SIZE and shots[(y - dy) * SIZE + x - dx] == 2
                    cand.append((2 if line else 1, ny * SIZE + nx))
        if not cand:
            return None
        best = max(w for w, _ in cand)
        return rng.choice([c for w, c in cand if w == best])

    def _density(self, side, shots, hits, free):
        """Сильный бот: считает, в скольких допустимых расстановках оставшихся кораблей участвует каждая клетка."""
        enemy = -side
        lengths = [len(self._cells(enemy, sid)) for sid in range(1, len(FLEET) + 1) if not self._sunk(enemy, sid)]
        score = [0] * (SIZE * SIZE)
        for length in lengths:
            for horiz in (True, False):
                for y in range(SIZE - (1 if horiz else length) + 1):
                    for x in range(SIZE - (length if horiz else 1) + 1):
                        cells = [(y * SIZE + x + i) if horiz else ((y + i) * SIZE + x) for i in range(length)]
                        if any(shots[c] in (1, 3) for c in cells):
                            continue
                        w = 1 + (30 if any(shots[c] == 2 for c in cells) else 0)
                        for c in cells:
                            if shots[c] == 0:
                                score[c] += w
        top = max(score[i] for i in free)
        return self.rng.choice([i for i in free if score[i] == top])

    # --- что видит игрок ---
    def view(self, side):
        enemy = -side
        out = {
            "phase": self.phase, "size": SIZE,
            "own": self.ships[side], "enemy_shots": self.shots[enemy], "radar": self.shots[side],
            "ready": {"me": self.ready[side], "opp": self.ready[enemy]},
            "stat": {"me": self.stat[side], "opp": self.stat[enemy]},
            "left": {"me": self.remaining(side), "opp": self.remaining(enemy)},
            "total": len(FLEET), "sunk": self.sunk_lengths(enemy),
            "last": self.last, "turn_age": round(time.time() - self.turn_at, 1),
            "wrecks": [self._cells(enemy, sid) for sid in range(1, len(FLEET) + 1) if self._sunk(enemy, sid)],
        }
        if self.phase == "over":
            out["enemy_ships"] = self.ships[enemy]
        return out

    def dump(self):
        return {"turn": self.turn, "phase": self.phase, "ships": _k(self.ships), "ready": _k(self.ready), "shots": _k(self.shots),
                "stat": _k(self.stat), "winner": self.winner, "n": self.n, "last": self.last}

    @classmethod
    def load(cls, d):
        if len(d["ships"]["1"]) != SIZE * SIZE:      # партия со старым полем 8x8 - расставляем заново
            return cls()
        e = cls.__new__(cls)
        e.rng = random
        e.turn, e.phase, e.winner, e.n, e.last = d["turn"], d["phase"], d.get("winner", 0), d.get("n", 0), d.get("last")
        e.ships, e.ready, e.shots, e.stat = _unk(d["ships"]), _unk(d["ready"]), _unk(d["shots"]), _unk(d["stat"])
        e.turn_at = time.time()
        return e


# =====================================================================
#                           РУССКАЯ РУЛЕТКА
# =====================================================================
MAX_HP = 4


class RouletteEngine:
    """Барабан со случайным набором боевых (L) и холостых (B) патронов, порядок скрыт, число каждого вида известно.
    Выстрел в соперника: боевой отнимает 1 HP, ход переходит. Выстрел в себя: боевой отнимает 1 HP и ход переходит,
    холостой - ход остаётся у стрелявшего (дополнительный ход). Когда барабан пуст, он заряжается заново, HP сохраняются."""
    kind = "rou"

    def __init__(self, rng=random):
        self.rng = rng
        self.hp = {1: MAX_HP, -1: MAX_HP}
        self.turn = rng.choice((1, -1))
        self.chamber = []
        self.loaded = None
        self.loads = 0
        self.n = 0
        self.last = None
        self.winner = 0
        self.turn_at = time.time()
        self._reload()

    def _reload(self):
        total = self.rng.randint(4, 8)
        live = max(1, min(total - 1, round(total * self.rng.uniform(0.3, 0.6))))
        self.chamber = ["L"] * live + ["B"] * (total - live)
        self.rng.shuffle(self.chamber)
        self.loaded = {"live": live, "blank": total - live, "total": total}
        self.loads += 1

    def counts(self):
        return self.chamber.count("L"), self.chamber.count("B")

    def act(self, side, a):
        if self.winner:
            raise GameError("Партия уже закончена.")
        if a.get("t") != "shoot" or a.get("target") not in ("self", "enemy"):
            raise GameError("Неизвестное действие.")
        if self.turn != side:
            raise GameError("Сейчас не твой ход.")
        shell = self.chamber.pop(0)
        target = side if a["target"] == "self" else -side
        dmg = 1 if shell == "L" else 0
        self.hp[target] -= dmg
        extra = a["target"] == "self" and shell == "B"
        if not extra:
            self.turn = -side
        self.n += 1
        self.last = {"n": self.n, "by": side, "target": a["target"], "shell": shell, "dmg": dmg, "extra": extra,
                     "hp": {"1": self.hp[1], "-1": self.hp[-1]}, "reload": None}
        if self.hp[target] <= 0:
            self.winner = -target
        elif not self.chamber:
            self._reload()
            self.last["reload"] = dict(self.loaded)
        self.turn_at = time.time()

    def bot_act(self, side, level=2):
        live, blank = self.counts()
        rng = self.rng
        if level == 1:
            target = rng.choice(("self", "enemy"))
        else:
            p = live / (live + blank)
            if live == 0:
                target = "self"                                  # безопасно и даёт ещё ход
            elif blank == 0:
                target = "enemy"
            elif self.hp[-side] == 1 and p >= 0.34:
                target = "enemy"
            elif self.hp[side] == 1 and p >= 0.34:
                target = "enemy"                                 # себе стрелять опасно
            else:
                target = "self" if p < 0.5 else "enemy"
            if level == 2 and rng.random() < 0.15:
                target = "self" if target == "enemy" else "enemy"
        self.act(side, {"t": "shoot", "target": target})

    def outcome(self):
        if self.winner:
            return ("1-0" if self.winner == 1 else "0-1"), "hp"
        return None

    def view(self, side):
        live, blank = self.counts()
        return {"hp": {"me": self.hp[side], "opp": self.hp[-side]}, "max_hp": MAX_HP,
                "live": live, "blank": blank, "left": live + blank, "loaded": self.loaded, "loads": self.loads,
                "last": self.last, "turn_age": round(time.time() - self.turn_at, 1)}

    def dump(self):
        return {"hp": _k(self.hp), "turn": self.turn, "chamber": self.chamber, "loaded": self.loaded, "loads": self.loads,
                "n": self.n, "last": self.last, "winner": self.winner}

    @classmethod
    def load(cls, d):
        e = cls.__new__(cls)
        e.rng = random
        e.hp, e.turn, e.chamber, e.loaded = _unk(d["hp"]), d["turn"], d["chamber"], d.get("loaded")
        e.loads, e.n, e.last, e.winner = d.get("loads", 1), d.get("n", 0), d.get("last"), d.get("winner", 0)
        e.turn_at = time.time()
        return e


# =====================================================================
#                                САПЁР
# =====================================================================
MINE_LEVELS = {1: (8, 8, 10), 2: (10, 10, 20), 3: (12, 12, 32)}      # столбцов, рядов, мин
MINE_NAMES = {1: "Лёгкий", 2: "Средний", 3: "Сложный"}
# значения клетки в view: 0..8 - открыта (число мин вокруг), 9 - закрыта, 10 - флажок, 11 - мина, 12 - взорвавшаяся мина, 13 - флажок мимо


class MinesEngine:
    """Сапёр. У каждого игрока своё поле, но набор мин общий (из одного seed). Первое открытие всегда безопасно."""
    kind = "mines"

    def __init__(self, level=2, rng=random):
        self.level = level if level in MINE_LEVELS else 2
        self.cols, self.rows, self.nmines = MINE_LEVELS[self.level]
        self.seed = rng.randrange(1 << 30)
        self.turn = 1
        self.p = {1: self._fresh(), -1: self._fresh()}

    @staticmethod
    def _fresh():
        return {"open": None, "flag": None, "mines": None, "status": "idle", "t0": 0.0, "t1": 0.0, "boom": -1}

    def _board(self, pl):
        if pl["open"] is None:
            n = self.cols * self.rows
            pl["open"], pl["flag"] = [False] * n, [False] * n

    def _nbrs(self, i):
        x, y = i % self.cols, i // self.cols
        for nx in range(x - 1, x + 2):
            for ny in range(y - 1, y + 2):
                if 0 <= nx < self.cols and 0 <= ny < self.rows and (nx, ny) != (x, y):
                    yield ny * self.cols + nx

    def _layout(self, first):
        """Набор мин из общего seed; мины рядом с первым нажатием переносятся на свободные клетки."""
        rng = random.Random(self.seed)
        order = list(range(self.cols * self.rows))
        rng.shuffle(order)
        mines = set(order[:self.nmines])
        safe = {first, *self._nbrs(first)}
        spare = [c for c in order[self.nmines:] if c not in safe]
        for m in sorted(mines & safe):
            mines.discard(m)
            mines.add(spare.pop(0))
        return sorted(mines)

    def _around(self, pl, i):
        ms = pl["mines"]
        return sum(1 for j in self._nbrs(i) if j in ms)

    def act(self, side, a):
        pl = self.p[side]
        self._board(pl)
        if pl["status"] in ("won", "lost"):
            raise GameError("Твоя партия уже закончена.")
        try:
            i = int(a.get("i"))
        except (TypeError, ValueError):
            raise GameError("Непонятная клетка.")
        if not 0 <= i < self.cols * self.rows:
            raise GameError("Непонятная клетка.")
        t = a.get("t")
        if t == "flag":
            if not pl["open"][i]:
                pl["flag"][i] = not pl["flag"][i]
            return
        if t != "open":
            raise GameError("Неизвестное действие.")
        if pl["flag"][i] or pl["open"][i]:
            return                                  # флажок защищает клетку, повторное нажатие ничего не ломает
        if pl["status"] == "idle":
            pl["mines"] = set(self._layout(i))
            pl["status"], pl["t0"] = "play", time.time()
        if i in pl["mines"]:
            pl["status"], pl["t1"], pl["boom"] = "lost", time.time(), i
            return
        stack = [i]
        while stack:                                 # открываем клетку и, если вокруг нет мин, всё пустое вокруг (без рекурсии)
            c = stack.pop()
            if pl["open"][c] or pl["flag"][c]:
                continue
            pl["open"][c] = True
            if self._around(pl, c) == 0:
                stack.extend(j for j in self._nbrs(c) if not pl["open"][j])
        if sum(pl["open"]) == self.cols * self.rows - self.nmines:
            pl["status"], pl["t1"] = "won", time.time()

    def _elapsed(self, pl):
        if pl["status"] == "idle":
            return 0.0
        return round((pl["t1"] if pl["status"] in ("won", "lost") else time.time()) - pl["t0"], 1)

    def outcome(self):
        a, b = self.p[1], self.p[-1]
        solo = self._solo
        done = lambda pl: pl["status"] in ("won", "lost")
        if solo:
            if done(a):
                return ("1-0" if a["status"] == "won" else "0-1"), ("cleared" if a["status"] == "won" else "boom")
            return None
        if not (done(a) and done(b)):
            return None
        if a["status"] != b["status"]:
            return ("1-0" if a["status"] == "won" else "0-1"), "mines"
        if a["status"] == "won":
            ta, tb = self._elapsed(a), self._elapsed(b)
            return ("1-0" if ta < tb else "0-1" if tb < ta else "1/2-1/2"), "time"
        oa, ob = sum(a["open"] or []), sum(b["open"] or [])
        return ("1-0" if oa > ob else "0-1" if ob > oa else "1/2-1/2"), "opened"

    _solo = False

    def bot_act(self, side, level=2):
        return

    def view(self, side):
        pl = self.p[side]
        self._board(pl)
        over = pl["status"] in ("won", "lost")
        cells = []
        for i in range(self.cols * self.rows):
            if pl["open"][i]:
                cells.append(self._around(pl, i))
            elif over and pl["mines"] and i in pl["mines"]:
                cells.append(12 if i == pl["boom"] else (10 if pl["flag"][i] else 11))
            elif over and pl["flag"][i]:
                cells.append(13)
            else:
                cells.append(10 if pl["flag"][i] else 9)
        other = self.p[-side]
        return {"cols": self.cols, "rows": self.rows, "mines": self.nmines, "level": self.level, "cells": cells,
                "status": pl["status"], "opened": sum(pl["open"]), "safe": self.cols * self.rows - self.nmines,
                "flags": sum(pl["flag"]), "time": self._elapsed(pl), "running": pl["status"] == "play",
                "opp": None if self._solo else {"status": other["status"], "opened": sum(other["open"] or []), "time": self._elapsed(other)}}

    def dump(self):
        def pdump(pl):
            return {"open": pl["open"], "flag": pl["flag"], "mines": sorted(pl["mines"]) if pl["mines"] is not None else None,
                    "status": pl["status"], "elapsed": self._elapsed(pl), "boom": pl["boom"]}
        return {"level": self.level, "seed": self.seed, "solo": self._solo, "p": _k({s: pdump(v) for s, v in self.p.items()})}

    @classmethod
    def load(cls, d):
        e = cls(d["level"])
        e.seed, e._solo = d["seed"], d.get("solo", False)
        now = time.time()
        for s, v in _unk(d["p"]).items():
            pl = e.p[s]
            pl["open"], pl["flag"], pl["status"], pl["boom"] = v["open"], v["flag"], v["status"], v.get("boom", -1)
            pl["mines"] = set(v["mines"]) if v["mines"] is not None else None
            el = v.get("elapsed", 0.0)
            pl["t0"] = now - el
            pl["t1"] = now if pl["status"] in ("won", "lost") else 0.0
        return e


# =====================================================================
#                                 ДОМИНО
# =====================================================================
class DominoEngine:
    """28 костей, по 7 каждому. Нет подходящей - берём из базара, базар пуст - пропуск.
    Выиграл тот, кто первым выложил всё; при «рыбе» - у кого меньше очков на руках."""
    kind = "domino"

    def __init__(self, rng=random):
        tiles = [[a, b] for a in range(7) for b in range(a, 7)]
        rng.shuffle(tiles)
        self.hands = {1: tiles[:7], -1: tiles[7:14]}
        self.bone, self.chain, self.winner, self.over, self.n, self.last = tiles[14:], [], 0, False, 0, None
        doubles = [(t[0], s) for s in (1, -1) for t in self.hands[s] if t[0] == t[1]]
        self.turn = max(doubles)[1] if doubles else rng.choice((1, -1))

    def ends(self, tile):
        """К каким концам подходит кость."""
        if not self.chain:
            return ["r"]
        return [e for e, v in (("l", self.chain[0][0]), ("r", self.chain[-1][1])) if v in tile]

    def _can(self, side):
        return any(self.ends(t) for t in self.hands[side])

    def act(self, side, a):
        if self.over:
            raise GameError("Партия уже закончена.")
        if self.turn != side:
            raise GameError("Сейчас не твой ход.")
        t, hand = a.get("t"), self.hands[side]
        if t == "play":
            i, end = a.get("i"), a.get("end")
            if type(i) is not int or not 0 <= i < len(hand) or end not in self.ends(hand[i]):
                raise GameError("Эта кость сюда не подходит.")
            x, y = hand.pop(i)
            if not self.chain:
                self.chain = [[x, y]]
            elif end == "l":
                v = self.chain[0][0]
                self.chain.insert(0, [x, y] if y == v else [y, x])
            else:
                v = self.chain[-1][1]
                self.chain.append([x, y] if x == v else [y, x])
            self.turn = -side
        elif t == "draw":
            if not self.bone:
                raise GameError("Базар пуст.")
            hand.append(self.bone.pop())
        elif t == "pass":
            if self._can(side) or self.bone:
                raise GameError("Пропускать ход сейчас нельзя.")
            self.turn = -side
        else:
            raise GameError("Неизвестное действие.")
        self.n += 1
        self.last = {"n": self.n, "by": side, "t": t}
        if not hand:
            self.over, self.winner = True, side
        elif not self.bone and not self._can(1) and not self._can(-1):
            a1, b1 = (sum(map(sum, self.hands[s])) for s in (1, -1))
            self.over, self.winner = True, 1 if a1 < b1 else -1 if b1 < a1 else 0

    def bot_act(self, side, level=2):
        hand = self.hands[side]
        moves = [(i, e) for i, t in enumerate(hand) for e in self.ends(t)]
        if not moves:
            return self.act(side, {"t": "draw" if self.bone else "pass"})
        if level == 1:
            i, end = random.choice(moves)
        else:       # сначала сбрасываем тяжёлые; сильный бот ещё бережёт разнообразие чисел на руках
            def score(m):
                t = hand[m[0]]
                keep = sum(1 for j, o in enumerate(hand) if j != m[0] and (t[0] in o or t[1] in o))
                return sum(t) + (3 if t[0] == t[1] else 0) + (2 * keep if level == 3 else 0)
            i, end = max(moves, key=score)
        self.act(side, {"t": "play", "i": i, "end": end})

    def outcome(self):
        if not self.over:
            return None
        res = {1: "1-0", -1: "0-1", 0: "1/2-1/2"}[self.winner]
        return res, "fish" if all(self.hands.values()) else "domino"

    def view(self, side):
        return {"hand": self.hands[side], "ends": [self.ends(t) for t in self.hands[side]], "chain": self.chain,
                "opp": len(self.hands[-side]), "bone": len(self.bone), "last": self.last,
                "opp_hand": self.hands[-side] if self.over else None}

    def dump(self):
        return {"hands": _k(self.hands), "bone": self.bone, "chain": self.chain, "turn": self.turn,
                "winner": self.winner, "over": self.over, "n": self.n, "last": self.last}

    @classmethod
    def load(cls, d):
        e = cls.__new__(cls)
        e.hands = _unk(d["hands"])
        for k in ("bone", "chain", "turn", "winner", "over", "n", "last"):
            setattr(e, k, d[k])
        return e


class LoneEngine(RouletteEngine):
    """«Одинокая»: 1 боевой из 6. Перед выстрелом обязательно крутить барабан (шанс всегда 1 из 6).
    Холостой в себя - ходишь ещё раз, холостой в соперника - ход переходит. Боевой решает партию."""
    kind = "lone"
    spun = False
    drop = False      # режим «понижение шанса»: крутить не обязательно, после холостого патронов остаётся меньше
    spins = 0
    max_hp = 1

    def __init__(self, rng=random):
        super().__init__(rng)
        self.hp = {1: 1, -1: 1}
        self._reload()

    def _reload(self):
        self.chamber = ["L"] + ["B"] * 5
        self.rng.shuffle(self.chamber)
        self.loaded, self.loads = {"live": 1, "blank": 5, "total": 6}, 1

    def act(self, side, a):
        if self.winner:
            raise GameError("Партия уже закончена.")
        if self.turn != side:
            raise GameError("Сейчас не твой ход.")
        if a.get("t") == "spin":
            old = self.chamber.index("L") if len(self.chamber) == 6 else -1
            self._reload()          # боевой патрон действительно встаёт на новое место (крутить можно сколько угодно)
            if old >= 0:            # барабан полный: новое место всегда отличается от прежнего, шанс остаётся 1 из 6
                new = self.rng.choice([i for i in range(6) if i != old])
                self.chamber = ["L" if i == new else "B" for i in range(6)]
            self.spun = True
            self.spins += 1
            return
        if not self.spun and not self.drop:
            raise GameError("Сначала прокрути барабан.")
        super().act(side, a)
        self.spun = False

    def bot_act(self, side, level=2):
        left = len(self.chamber)
        if not self.drop:
            if not self.spun:
                return self.act(side, {"t": "spin"})
            target = "self" if random.random() < (0.5, 0.7, 0.9)[level - 1] else "enemy"
        elif level == 1:
            target = random.choice(("self", "enemy"))
        elif left <= 2:
            target = "enemy"
        elif left == 3 and random.random() < 0.5:
            return self.act(side, {"t": "spin"})
        else:
            target = "self"
        self.act(side, {"t": "shoot", "target": target})

    def view(self, side):
        left = len(self.chamber) if self.drop else 6
        return {**super().view(side), "max_hp": 1, "spun": self.spun, "drop": self.drop, "spins": self.spins,
                "live": 1, "blank": left - 1, "left": left}

    def dump(self):
        return {**super().dump(), "spun": self.spun, "drop": self.drop, "spins": self.spins}

    @classmethod
    def load(cls, d):
        e = super().load(d)
        e.spun, e.drop, e.spins = d.get("spun", False), d.get("drop", False), d.get("spins", 0)
        return e


class Domino101(DominoEngine):
    """Матч из нескольких раундов до 101 очка: победитель раунда получает очки с рук соперника (при «рыбе» - разницу)."""
    kind = "dom101"
    TARGET = 101

    def __init__(self, rng=random):
        super().__init__(rng)
        self.score, self.round, self.result = {1: 0, -1: 0}, 1, None

    def act(self, side, a):
        super().act(side, a)
        if not self.over:
            return
        pips = {s: sum(map(sum, self.hands[s])) for s in (1, -1)}
        w = self.winner
        points = abs(pips[1] - pips[-1]) if all(self.hands.values()) else pips[-w]
        if w:
            self.score[w] += points
        self.result = {"round": self.round, "winner": w, "points": points if w else 0, "fish": all(self.hands.values())}
        if w and self.score[w] >= self.TARGET:
            return
        score, rnd, res, n = self.score, self.round + 1, self.result, self.n
        DominoEngine.__init__(self, random)
        self.score, self.round, self.result, self.n = score, rnd, res, n
        if w:
            self.turn = w

    def view(self, side):
        r = self.result
        return {**super().view(side), "score": {"me": self.score[side], "opp": self.score[-side]}, "round": self.round,
                "target": self.TARGET, "result": r and {**r, "mine": r["winner"] == side}}

    def outcome(self):
        if not self.over:
            return None
        return ("1-0" if self.winner == 1 else "0-1"), "match"

    def dump(self):
        return {**super().dump(), "score": _k(self.score), "round": self.round, "result": self.result}

    @classmethod
    def load(cls, d):
        e = super().load(d)
        e.score, e.round, e.result = _unk(d["score"]), d["round"], d.get("result")
        return e


ITEMS = ["glass", "beer", "cigs", "cuffs", "saw", "phone", "inverter", "adren", "pills"]


class BuckEngine:
    """Дробовик и предметы. Матч до двух побед в раундах. Порядок патронов знает только сервер."""
    kind = "buck"

    def __init__(self, rng=random):
        self.wins, self.round, self.n, self.last = {1: 0, -1: 0}, 0, 0, None
        self.secret, self.winner, self.turn = {1: None, -1: None}, 0, rng.choice((1, -1))
        self._new_round()

    def _new_round(self):
        self.round += 1
        self.max = random.randint(2, 4)
        self.hp, self.items = {1: self.max, -1: self.max}, {1: [], -1: []}
        self.cuffed, self.saw = 0, False
        self._load()

    def _load(self):
        total = random.randint(2, 8)
        live = max(1, total // 2)
        self.chamber = ["L"] * live + ["B"] * (total - live)
        random.shuffle(self.chamber)
        self.loaded = {"live": live, "blank": total - live}
        self.known = {1: None, -1: None}
        add = random.choice((2, 2, 3))
        for s in (1, -1):
            free = [i for i in ITEMS if i not in self.items[s]]          # без повторов, всего не больше четырёх
            self.items[s] = self.items[s] + random.sample(free, max(0, min(add, 4 - len(self.items[s]))))

    def _tell(self, side, text):
        self.secret[side] = {"n": self.n, "text": text}

    def _event(self, **kw):
        self.last = {"n": self.n, "reload": None, **kw}

    def act(self, side, a):
        if self.winner:
            raise GameError("Партия уже закончена.")
        if self.turn != side:
            raise GameError("Сейчас не твой ход.")
        if a.get("t") == "use":
            self._use(side, a.get("item"), a.get("steal"))
        elif a.get("t") == "shoot" and a.get("target") in ("self", "enemy"):
            self._shoot(side, a["target"])
        else:
            raise GameError("Неизвестное действие.")

    def _use(self, side, item, steal):
        if item not in self.items[side]:
            raise GameError("У тебя нет такого предмета.")
        eff = item
        if self.final and (item in ("cigs", "pills") or steal in ("cigs", "pills")):
            raise GameError("Финальный раунд: лечения нет.")
        if item == "adren":
            if steal == "adren" or steal not in self.items[-side]:
                raise GameError("Выбери предмет соперника.")
            eff = steal
        if eff == "cuffs" and self.cuffed:
            raise GameError("Наручники уже надеты.")
        if eff == "saw" and self.saw:
            raise GameError("Ствол уже спилен.")
        self.items[side].remove(item)
        if item == "adren":
            self.items[-side].remove(eff)
        self.n += 1
        ev = {"by": side, "t": "use", "item": item, "stolen": eff if item == "adren" else None}
        name = {"L": "боевой", "B": "холостой"}
        if eff == "glass":
            self.known[side] = self.chamber[0]
            self._tell(side, "Патрон в стволе: " + name[self.chamber[0]])
        elif eff == "beer":
            ev["shell"] = self.chamber.pop(0)
            self.known = {1: None, -1: None}
        elif eff == "cigs":
            self.hp[side] = min(self.max, self.hp[side] + 1)
        elif eff == "cuffs":
            self.cuffed = -side
        elif eff == "saw":
            self.saw = True
        elif eff == "phone":
            if len(self.chamber) < 2:
                self._tell(side, "Голос в трубке: «Тебе не повезло…»")
            else:
                i = random.randrange(1, len(self.chamber))
                self._tell(side, f"Голос в трубке: «Патрон №{i + 1} — {name[self.chamber[i]]}»")
        elif eff == "inverter":
            self.chamber[0] = "B" if self.chamber[0] == "L" else "L"
            for s in (1, -1):
                if self.known[s]:
                    self.known[s] = self.chamber[0]
        elif eff == "pills":
            ev["heal"] = 2 if random.random() < 0.5 else -1
            self.hp[side] = min(self.max, self.hp[side] + ev["heal"])
        self._event(**ev)
        self._after(side)

    def _shoot(self, side, target):
        shell = self.chamber.pop(0)
        aim = side if target == "self" else -side
        dmg = (2 if self.saw else 1) if shell == "L" else 0
        self.hp[aim] -= dmg
        sawed, self.saw = self.saw, False
        self.known = {1: None, -1: None}
        self.n += 1
        keep = target == "self" and shell == "B"
        skipped = False
        if not keep:
            if self.cuffed == -side:
                self.cuffed, skipped = 0, True
            else:
                self.turn = -side
        self._event(by=side, t="shoot", target=target, shell=shell, dmg=dmg, sawed=sawed, skipped=skipped)
        self._after(side)

    def _after(self, side):
        dead = next((s for s in (1, -1) if self.hp[s] <= 0), 0)
        if dead:
            self.wins[-dead] += 1
            self.last["round_won"] = -dead
            if self.wins[-dead] >= 2:
                self.winner = -dead
            else:
                self.turn = dead
                self._new_round()
                self.last["reload"] = self.loaded
        elif not self.chamber:
            self._load()
            self.last["reload"] = self.loaded

    @property
    def final(self):
        return self.wins[1] == 1 and self.wins[-1] == 1

    def bot_act(self, side, level=2):
        have, known = [i for i in self.items[side] if not (self.final and i in ("cigs", "pills"))], self.known[side]

        def use(i):
            self.act(side, {"t": "use", "item": i})

        if level > 1:
            if "cigs" in have and self.hp[side] < self.max:
                return use("cigs")
            if known is None and "glass" in have:
                return use("glass")
            if known == "L" and "saw" in have and not self.saw:
                return use("saw")
            if known == "L" and "cuffs" in have and not self.cuffed and len(self.chamber) > 1:
                return use("cuffs")
        p = self.chamber.count("L") / len(self.chamber)
        if level > 1 and known is None and "beer" in have and 0.3 < p < 0.7:
            return use("beer")
        if level == 1 and have and random.random() < 0.3:
            i = random.choice(have)
            if not (i == "adren" or (i == "cuffs" and self.cuffed) or (i == "saw" and self.saw)):
                return use(i)
        shoot_enemy = known == "L" or (known is None and p >= 0.5)
        self.act(side, {"t": "shoot", "target": "enemy" if shoot_enemy else "self"})

    def outcome(self):
        return (("1-0" if self.winner == 1 else "0-1"), "buck") if self.winner else None

    def view(self, side):
        return {"final": self.final, "hp": {"me": self.hp[side], "opp": self.hp[-side]}, "max": self.max, "items": {"me": self.items[side], "opp": self.items[-side]},
                "loaded": self.loaded, "left": len(self.chamber), "saw": self.saw, "round": self.round,
                "cuffed": "me" if self.cuffed == side else "opp" if self.cuffed == -side else None,
                "wins": {"me": self.wins[side], "opp": self.wins[-side]}, "last": self.last, "secret": self.secret[side]}

    def dump(self):
        return {k: (_k(v) if isinstance(v, dict) and 1 in v else v) for k, v in self.__dict__.items()}

    @classmethod
    def load(cls, d):
        e = cls.__new__(cls)
        e.__dict__.update({k: (_unk(v) if isinstance(v, dict) and "1" in v else v) for k, v in d.items()})
        return e


ENGINES = {"buck": BuckEngine, "domino": DominoEngine, "lone": LoneEngine, "dom101": Domino101, "sea": SeaEngine, "rou": RouletteEngine, "mines": MinesEngine}
