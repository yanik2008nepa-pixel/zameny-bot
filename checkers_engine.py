"""Русские шашки: правила и простой компьютерный соперник. Только стандартная библиотека Python.

Клетки нумеруются как в шахматах: a1 = 0 ... h8 = 63 (клетка = ряд * 8 + колонка). Играют только по тёмным клеткам (a1 тёмная).
Шашки: 1 / -1 - простая белая / чёрная, 2 / -2 - дамка. Белые ходят вверх.
Ход - кортеж (путь, взятые, превращение):
  путь - клетки от начальной до конечной (при взятии - все остановки по пути),
  взятые - клетки побитых шашек, превращение - стала ли простая шашка дамкой.

Правила: бить обязательно (в любую сторону, можно не самым длинным путём, но серию надо закончить), дамка летающая,
побитые шашки снимаются после хода (нельзя перепрыгнуть одну шашку дважды), простая шашка, дошедшая до края
по ходу взятия, становится дамкой и продолжает бить как дамка.
Побеждает тот, кто лишил соперника шашек или ходов. Ничья: троекратное повторение позиции или 15 ходов (30 полуходов)
одними дамками без взятий.
"""
import random
import time

FILES = "abcdefgh"
DIRS = ((1, 1), (-1, 1), (1, -1), (-1, -1))     # первые две - вверх (вперёд для белых), последние две - вниз
FORWARD = {1: (0, 1), -1: (2, 3)}
KINGS_DRAW_PLIES = 30


def sq_name(s: int) -> str:
    return FILES[s & 7] + str((s >> 3) + 1)


def sq_index(name: str) -> int:
    if not isinstance(name, str) or len(name) != 2 or name[0] not in FILES or name[1] not in "12345678":
        raise ValueError(f"плохая клетка: {name!r}")
    s = (int(name[1]) - 1) * 8 + FILES.index(name[0])
    if ((s & 7) + (s >> 3)) % 2:
        raise ValueError(f"светлая клетка: {name!r}")
    return s


def uci(m) -> str:
    return "-".join(sq_name(s) for s in m[0])


def san(m) -> str:
    return (":" if m[1] else "-").join(sq_name(s) for s in m[0])


# лучи от каждой клетки по четырём диагоналям
RAYS = [[[] for _ in DIRS] for _ in range(64)]
for _s in range(64):
    _f, _r = _s & 7, _s >> 3
    for _i, (_df, _dr) in enumerate(DIRS):
        _x, _y = _f + _df, _r + _dr
        while 0 <= _x < 8 and 0 <= _y < 8:
            RAYS[_s][_i].append(_y * 8 + _x)
            _x += _df
            _y += _dr


class Board:
    def __init__(self):
        self.b = [0] * 64
        for s in range(64):
            f, r = s & 7, s >> 3
            if (f + r) % 2 == 0:
                if r < 3:
                    self.b[s] = 1
                elif r > 4:
                    self.b[s] = -1
        self.turn = 1
        self.quiet = 0          # полуходов подряд без взятия и без хода простой шашкой
        self.stack = []
        self.keys = [self._key()]

    def _key(self):
        return (tuple(self.b), self.turn)

    def copy(self) -> "Board":
        c = Board.__new__(Board)
        c.b = self.b[:]
        c.turn, c.quiet = self.turn, self.quiet
        c.stack = []
        c.keys = self.keys[:]
        return c

    def fen(self) -> str:
        """Расположение шашек в виде строки как в шахматном FEN: M/K - белые простая/дамка, m/k - чёрные."""
        rows = []
        for r in range(7, -1, -1):
            row, empty = "", 0
            for f in range(8):
                pc = self.b[r * 8 + f]
                if not pc:
                    empty += 1
                    continue
                if empty:
                    row += str(empty)
                    empty = 0
                ch = "m" if abs(pc) == 1 else "k"
                row += ch.upper() if pc > 0 else ch
            rows.append(row + (str(empty) if empty else ""))
        return "/".join(rows) + " " + ("w" if self.turn == 1 else "b")

    def san(self, m) -> str:
        return san(m)

    # ----- ходы -----
    def _can_jump(self, pos, color, king, captured) -> bool:
        b = self.b
        for ray in RAYS[pos]:
            if not king:
                if len(ray) > 1 and b[ray[0]] * color < 0 and ray[0] not in captured and b[ray[1]] == 0:
                    return True
                continue
            i, n = 0, len(ray)
            while i < n and b[ray[i]] == 0:
                i += 1
            if i + 1 < n and b[ray[i]] * color < 0 and ray[i] not in captured and b[ray[i + 1]] == 0:
                return True
        return False

    def _jumps(self, pos, color, king, captured, path, out):
        """Все серии взятий, продолжающие путь. Побитые шашки остаются на доске до конца хода (captured)."""
        b = self.b
        found = False
        for ray in RAYS[pos]:
            if not king:
                if len(ray) < 2:
                    continue
                over, land = ray[0], ray[1]
                if b[over] * color < 0 and over not in captured and b[land] == 0:
                    found = True
                    promoted = (land >> 3) == (7 if color == 1 else 0)
                    self._jumps(land, color, promoted, captured + (over,), path + [land], out)
                continue
            i, n = 0, len(ray)
            while i < n and b[ray[i]] == 0:
                i += 1
            if i >= n:
                continue
            over = ray[i]
            if b[over] * color >= 0 or over in captured:
                continue
            lands, j = [], i + 1
            while j < n and b[ray[j]] == 0:
                lands.append(ray[j])
                j += 1
            if not lands:
                continue
            found = True
            cap2 = captured + (over,)
            cont = [x for x in lands if self._can_jump(x, color, True, cap2)]
            for x in (cont or lands):      # если с какого-то поля можно бить дальше, остановиться на другом нельзя
                self._jumps(x, color, True, cap2, path + [x], out)
        if not found and captured:
            out.append((tuple(path), captured))

    def legal_moves(self):
        b, color = self.b, self.turn
        end = 7 if color == 1 else 0
        caps = []
        for s in range(64):
            pc = b[s]
            if pc * color <= 0:
                continue
            king = abs(pc) == 2
            b[s] = 0                       # шашка «в воздухе»: её клетка свободна
            out = []
            self._jumps(s, color, king, (), [s], out)
            b[s] = pc
            for path, taken in out:
                promo = (not king) and any((p >> 3) == end for p in path[1:])
                caps.append((path, taken, promo))
        if caps:
            return caps
        moves = []
        for s in range(64):
            pc = b[s]
            if pc * color <= 0:
                continue
            if abs(pc) == 1:
                for di in FORWARD[color]:
                    ray = RAYS[s][di]
                    if ray and b[ray[0]] == 0:
                        moves.append(((s, ray[0]), (), (ray[0] >> 3) == end))
            else:
                for ray in RAYS[s]:
                    for t in ray:
                        if b[t]:
                            break
                        moves.append(((s, t), (), False))
        return moves

    def find_move(self, path):
        t = tuple(path)
        for m in self.legal_moves():
            if m[0] == t:
                return m
        return None

    def push(self, m):
        path, caps, promo = m
        b = self.b
        s, t = path[0], path[-1]
        pc = b[s]
        self.stack.append((s, t, pc, tuple((c, b[c]) for c in caps), self.quiet))
        b[s] = 0
        for c in caps:
            b[c] = 0
        b[t] = pc * 2 if promo else pc
        self.quiet = 0 if caps or abs(pc) == 1 else self.quiet + 1
        self.turn = -self.turn

    def pop(self):
        s, t, pc, taken, quiet = self.stack.pop()
        b = self.b
        b[t] = 0
        b[s] = pc
        for c, v in taken:
            b[c] = v
        self.turn = -self.turn
        self.quiet = quiet

    def play(self, m):
        """push + запоминаем позицию для правила повторений"""
        self.push(m)
        self.keys.append(self._key())

    def unplay(self):
        self.keys.pop()
        self.pop()

    # ----- итог партии -----
    def outcome(self):
        """None, если партия продолжается, иначе (результат, причина)."""
        if not self.legal_moves():
            return ("0-1" if self.turn == 1 else "1-0"), "nomoves"
        if self.keys.count(self.keys[-1]) >= 3:
            return "1/2-1/2", "repetition"
        if self.quiet >= KINGS_DRAW_PLIES and all(abs(v) == 2 for v in self.b if v):
            return "1/2-1/2", "kings15"
        return None


# ---------- компьютерный соперник ----------
MAN, KING = 100, 300
MATE = 100000
INF = 10 ** 9


def evaluate(board: Board) -> int:
    """Оценка с точки зрения стороны, чей сейчас ход."""
    score = 0
    for s, pc in enumerate(board.b):
        if not pc:
            continue
        f, r = s & 7, s >> 3
        if pc < 0:                 # чёрные: поворачиваем доску на 180 градусов, дальше как у белых
            f, r = 7 - f, 7 - r
        if abs(pc) == 1:
            v = MAN + r * 5 + (6 if 2 <= f <= 5 and 2 <= r <= 5 else 0) + (8 if r == 0 and f in (2, 4) else 0)
        else:
            v = KING + (15 if f == r else 0)       # дамка на большой дороге (a1-h8) сильнее
        score += v if pc > 0 else -v
    return score * board.turn


class _Timeout(Exception):
    pass


class _Search:
    def __init__(self, board: Board, deadline):
        self.board, self.deadline, self.nodes = board, deadline, 0

    def _tick(self):
        self.nodes += 1
        if self.deadline is not None and not self.nodes & 127 and time.monotonic() > self.deadline:
            raise _Timeout()

    def negamax(self, depth, alpha, beta, ply):
        self._tick()
        bd = self.board
        moves = bd.legal_moves()
        if not moves:
            return -MATE + ply
        if depth <= 0 and not (moves[0][1] and ply < 40):    # бить обязательно: доигрываем размен до тихой позиции
            return evaluate(bd)
        if len(moves) > 1:
            moves.sort(key=lambda m: -len(m[1]))
        best = -INF
        for m in moves:
            bd.push(m)
            score = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
            bd.pop()
            if score > best:
                best = score
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best


# уровень: (макс. глубина, секунд на ход, случайный разброс оценки)
LEVELS = {1: (2, 0.3, 70), 2: (5, 1.0, 12), 3: (10, 2.5, 0)}


def choose_move(board: Board, level: int = 2, rng=random):
    """Выбирает ход для стороны, чей сейчас ход. Работает с копией: переданную доску не меняет."""
    board = board.copy()
    moves = board.legal_moves()
    if not moves:
        return None
    if len(moves) == 1:
        return moves[0]
    rng.shuffle(moves)
    max_depth, seconds, noise = LEVELS.get(level, LEVELS[2])
    deadline = time.monotonic() + seconds
    search = _Search(board, None)
    best_move, scored = moves[0], None
    for depth in range(1, max_depth + 1):
        search.deadline = None if depth == 1 else deadline
        try:
            ordered = moves if scored is None else [m for m, _ in scored]
            results, alpha = [], -INF
            for m in ordered:
                board.push(m)
                score = -search.negamax(depth - 1, -INF, -(alpha if not noise else -INF), 1)
                board.pop()
                results.append((m, score))
                if not noise and score > alpha:
                    alpha = score
            results.sort(key=lambda x: -x[1])
        except _Timeout:
            break      # время вышло: берём результат прошлой, полностью завершённой глубины
        scored = results
        best_move = scored[0][0]
        if abs(scored[0][1]) >= MATE - 100:
            break
    if scored and noise:
        top = scored[0][1]
        cand = [m for m, s in scored if s >= top - noise]
        weights = [1.0 + (s - (top - noise)) / max(noise, 1) for m, s in scored if s >= top - noise]
        best_move = rng.choices(cand, weights=weights)[0]
    return best_move
