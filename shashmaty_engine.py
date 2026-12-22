"""Шашхматы: правила (шашки + шахматы + Хаос) и простой компьютерный соперник. Только стандартная библиотека Python.

Клетки как в шахматах: a1 = 0 ... h8 = 63 (клетка = ряд * 8 + колонка). Фигуры хранятся числами: знак - цвет (+ белые, - чёрные),
модуль - вид: 1 шашка, 2 дамка, 3 пешка, 4 конь, 5 слон, 6 ладья, 7 ферзь, 8 король.
Ход - кортеж (путь, взятые, превращение):
  путь - клетки хода (у шашек при серии взятий - все остановки; у шахматных фигур всегда две клетки: откуда и куда),
  взятые - клетки побитых фигур,
  превращение - у шашки True/False (становится дамкой), у пешки - вид новой фигуры (4..7) или 0.

Особенности правил (по своду «Шашхматы»):
  * шашки и дамки - по правилам русских шашек, бьют любые фигуры соперника, стоящие на тёмных клетках;
  * шахматные фигуры - как в шахматах, но без рокировки и взятия на проходе, а пешка ходит только на одну клетку;
  * обязательное взятие возникает, только если бить может шашка, дамка или пешка; тогда ходить можно только со взятием,
    но бить разрешено любой фигурой (в том числе ладьёй, конём, слоном, ферзём и королём);
  * если у стороны нет ни одного обычного хода, заблокированные пешки получают «аварийный» ход по диагонали вперёд на свободную клетку;
  * если и так ходов нет - ход пропускается; если нет ходов у обеих сторон - ничья;
  * король появляется только от Хаоса; ход легален, только если после него король не может быть побит;
  * Хаос после каждых двух полных раундов (4 хода, пропуски считаются) превращает по одной шахматной фигуре каждой стороны.
"""
import random
import time

from checkers_engine import RAYS as DIAG

FILES = "abcdefgh"
MAN, DAME, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = range(1, 9)
LETTER = {MAN: "M", DAME: "D", PAWN: "P", KNIGHT: "N", BISHOP: "B", ROOK: "R", QUEEN: "Q", KING: "K"}
TYPE_OF = {v: k for k, v in LETTER.items()}
CHESS_TYPES = (PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING)
PROMO_TYPES = (QUEEN, ROOK, BISHOP, KNIGHT)
NO_PROGRESS_PLIES = 150         # запасное правило: без взятий и ходов шашек/пешек столько полуходов - ничья
CHAOS_EVERY = 4                 # полуходов между вмешательствами Хаоса (2 полных раунда)


def sq_name(s: int) -> str:
    return FILES[s & 7] + str((s >> 3) + 1)


def sq_index(name: str) -> int:
    if not isinstance(name, str) or len(name) != 2 or name[0] not in FILES or name[1] not in "12345678":
        raise ValueError(f"плохая клетка: {name!r}")
    return (int(name[1]) - 1) * 8 + FILES.index(name[0])


def _rays(dirs):
    out = [[[] for _ in dirs] for _ in range(64)]
    for s in range(64):
        f, r = s & 7, s >> 3
        for i, (df, dr) in enumerate(dirs):
            x, y = f + df, r + dr
            while 0 <= x < 8 and 0 <= y < 8:
                out[s][i].append(y * 8 + x)
                x += df
                y += dr
    return out


def _jumps_table(deltas):
    out = []
    for s in range(64):
        f, r = s & 7, s >> 3
        out.append([(r + dr) * 8 + f + df for df, dr in deltas if 0 <= f + df < 8 and 0 <= r + dr < 8])
    return out


ORTHO = _rays(((1, 0), (-1, 0), (0, 1), (0, -1)))
KNIGHT_T = _jumps_table([(1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)])
KING_T = _jumps_table([(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)])
FORWARD_DIAG = {1: (0, 1), -1: (2, 3)}      # номера диагональных лучей «вперёд» для шашки


def uci(m, pc: int) -> str:
    """Запись хода для хранения: c3-d4, c3-e5-g7, e7-e8=Q."""
    s = "-".join(sq_name(x) for x in m[0])
    if abs(pc) == PAWN and m[2]:
        s += "=" + LETTER[m[2]]
    return s


GLYPH = {PAWN: "♟", KNIGHT: "♞", BISHOP: "♝", ROOK: "♜", QUEEN: "♛", KING: "♚"}


def san(m, pc: int) -> str:
    t = abs(pc)
    s = (":" if m[1] else "-").join(sq_name(x) for x in m[0])
    if t not in (MAN, DAME):
        s = GLYPH[t] + s
        if t == PAWN and m[2]:
            s += "=" + GLYPH[m[2]]
    return s


class Board:
    def __init__(self):
        self.b = [0] * 64
        for s in range(64):
            f, r = s & 7, s >> 3
            if (f + r) % 2:
                continue
            if r < 2:
                self.b[s] = MAN
            elif r == 2:
                self.b[s] = PAWN
            elif r == 5:
                self.b[s] = -PAWN
            elif r > 5:
                self.b[s] = -MAN
        self.turn = 1
        self.ply = 0                # сколько ходов (и пропусков) сделано
        self.quiet = 0
        self.chaos_done = 0         # на каком ply Хаос уже вмешался
        self.king_dead = 0          # кто убил короля (1/-1), если убил
        self.stack = []

    def copy(self) -> "Board":
        c = Board.__new__(Board)
        c.b = self.b[:]
        c.turn, c.ply, c.quiet, c.chaos_done, c.king_dead = self.turn, self.ply, self.quiet, self.chaos_done, self.king_dead
        c.stack = []
        return c

    def fen(self) -> str:
        """Расстановка как в шахматном FEN. Буквы: M/D - шашка/дамка, P N B R Q K - шахматные фигуры; заглавные - белые."""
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
                ch = LETTER[abs(pc)]
                row += ch if pc > 0 else ch.lower()
            rows.append(row + (str(empty) if empty else ""))
        return "/".join(rows) + " " + ("w" if self.turn == 1 else "b")

    def san(self, m) -> str:
        return san(m, self.b[m[0][0]])

    def uci(self, m) -> str:
        return uci(m, self.b[m[0][0]])

    # ---------- шашечные взятия (серии, дамки летающие) ----------
    def _can_jump(self, pos, color, king, captured) -> bool:
        b = self.b
        for ray in DIAG[pos]:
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
        b = self.b
        found = False
        for ray in DIAG[pos]:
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
            for x in (cont or lands):
                self._jumps(x, color, True, cap2, path + [x], out)
        if not found and captured:
            out.append((tuple(path), captured))

    def _draughts_captures(self, s, color):
        b = self.b
        pc = b[s]
        king = abs(pc) == DAME
        b[s] = 0
        out = []
        self._jumps(s, color, king, (), [s], out)
        b[s] = pc
        end = 7 if color == 1 else 0
        return [(path, taken, (not king) and any((p >> 3) == end for p in path[1:])) for path, taken in out]

    # ---------- нападение на клетку (для безопасности короля) ----------
    def attacked(self, sq, by) -> bool:
        b = self.b
        f, r = sq & 7, sq >> 3
        pr = r - by
        if 0 <= pr < 8:
            for df in (-1, 1):
                nf = f + df
                if 0 <= nf < 8 and b[pr * 8 + nf] == by * PAWN:
                    return True
        for t in KNIGHT_T[sq]:
            if b[t] == by * KNIGHT:
                return True
        for t in KING_T[sq]:
            if b[t] == by * KING:
                return True
        for ray in ORTHO[sq]:
            for x in ray:
                v = b[x]
                if v:
                    if v * by > 0 and abs(v) in (ROOK, QUEEN):
                        return True
                    break
        for ray in DIAG[sq]:
            for x in ray:
                v = b[x]
                if v:
                    if v * by > 0 and abs(v) in (BISHOP, QUEEN):
                        return True
                    break
        if (f + r) % 2 == 0:        # шашки бьют только по тёмным клеткам
            for x in range(64):
                v = b[x]
                if v * by > 0 and abs(v) in (MAN, DAME):
                    for _, taken, _p in self._draughts_captures(x, by):
                        if sq in taken:
                            return True
        return False

    def in_check(self, color=None) -> bool:
        color = color or self.turn
        try:
            k = self.b.index(color * KING)
        except ValueError:
            return False
        return self.attacked(k, -color)

    # ---------- генерация ходов ----------
    def _pawn_moves(self, s, color, diag_only=False):
        """Ходы пешки: (толчки, взятия). В аварийном режиме (diag_only) - шаг по диагонали на свободную клетку."""
        b = self.b
        f, r = s & 7, s >> 3
        nr = r + color
        if not 0 <= nr < 8:
            return [], []
        end = nr == (7 if color == 1 else 0)
        pushes, caps = [], []

        def add(lst, t, taken):
            if end:
                lst.extend(((s, t), taken, p) for p in PROMO_TYPES)
            else:
                lst.append(((s, t), taken, 0))

        if not diag_only and b[nr * 8 + f] == 0:
            add(pushes, nr * 8 + f, ())
        for df in (-1, 1):
            nf = f + df
            if not 0 <= nf < 8:
                continue
            t = nr * 8 + nf
            if diag_only:
                if b[t] == 0:
                    add(pushes, t, ())
            elif b[t] * color < 0:
                add(caps, t, (t,))
        return pushes, caps

    def _pseudo(self, color):
        """(обязательные взятия, остальные ходы) без проверки безопасности короля."""
        b = self.b
        mand, other = [], []
        for s in range(64):
            pc = b[s]
            if pc * color <= 0:
                continue
            t = abs(pc)
            if t == PAWN:
                pushes, caps = self._pawn_moves(s, color)
                other += pushes
                mand += caps
            elif t == MAN or t == DAME:
                caps = self._draughts_captures(s, color)
                if caps:
                    mand += caps
                elif t == MAN:
                    end = 7 if color == 1 else 0
                    for di in FORWARD_DIAG[color]:
                        ray = DIAG[s][di]
                        if ray and b[ray[0]] == 0:
                            other.append(((s, ray[0]), (), (ray[0] >> 3) == end))
                else:
                    for ray in DIAG[s]:
                        for x in ray:
                            if b[x]:
                                break
                            other.append(((s, x), (), False))
            elif t == KNIGHT or t == KING:
                for x in (KNIGHT_T if t == KNIGHT else KING_T)[s]:
                    if b[x] * color <= 0:
                        other.append(((s, x), (x,) if b[x] else (), 0))
            else:
                rays = []
                if t in (ROOK, QUEEN):
                    rays += ORTHO[s]
                if t in (BISHOP, QUEEN):
                    rays += DIAG[s]
                for ray in rays:
                    for x in ray:
                        v = b[x]
                        if v * color > 0:
                            break
                        other.append(((s, x), (x,) if v else (), 0))
                        if v:
                            break
        return mand, other

    def _safe(self, m, color) -> bool:
        if color * KING not in self.b:
            return True
        undo = self._apply(m)
        try:
            k = self.b.index(color * KING)
        except ValueError:
            k = None
        ok = k is None or not self.attacked(k, -color)
        self._undo(undo)
        return ok

    def _emergency(self, color):
        out = []
        for s in range(64):
            if self.b[s] == color * PAWN:
                out += self._pawn_moves(s, color, diag_only=True)[0]
        return out

    def legal_moves(self):
        color = self.turn
        mand, other = self._pseudo(color)
        mand = [m for m in mand if self._safe(m, color)]
        if mand:
            # обязательное взятие есть: исполнить его можно любой фигурой - берут и шашки/пешки, и ладьи, кони, слоны, ферзь, король
            return mand + [m for m in other if m[1] and self._safe(m, color)]
        other = [m for m in other if self._safe(m, color)]
        if other:
            return other
        return [m for m in self._emergency(color) if self._safe(m, color)]

    def must_capture(self, moves) -> bool:
        """Есть ли обязательное взятие (у шашки, дамки или пешки)."""
        return any(m[1] and abs(self.b[m[0][0]]) in (MAN, DAME, PAWN) for m in moves)

    def find_move(self, path, promo=0):
        t = tuple(path)
        found = [m for m in self.legal_moves() if m[0] == t]
        if not found:
            return None
        for m in found:
            if m[2] == promo or (isinstance(m[2], bool) and not promo):
                return m
        return found[0] if len(found) == 1 else next((m for m in found if m[2] == QUEEN), found[0])

    # ---------- применение ходов ----------
    def _apply(self, m):
        path, caps, promo = m
        b = self.b
        s, t = path[0], path[-1]
        pc = b[s]
        changes = [(s, pc), (t, b[t])] + [(c, b[c]) for c in caps if c != t]
        b[s] = 0
        for c in caps:
            b[c] = 0
        kind = abs(pc)
        sign = 1 if pc > 0 else -1
        if kind == MAN and promo:
            b[t] = sign * DAME
        elif kind == PAWN and promo:
            b[t] = sign * promo
        else:
            b[t] = pc
        return changes

    def _undo(self, changes):
        for sq, v in reversed(changes):
            self.b[sq] = v

    def push(self, m):
        path, caps, _ = m
        pc = self.b[path[0]]
        prev_dead = self.king_dead
        for c in caps:
            if abs(self.b[c]) == KING:
                self.king_dead = 1 if pc > 0 else -1
        undo = self._apply(m)
        quiet = self.quiet
        self.quiet = 0 if caps or abs(pc) in (MAN, PAWN) else quiet + 1
        self.ply += 1
        self.turn = -self.turn
        self.stack.append((undo, quiet, prev_dead))

    def pop(self):
        undo, quiet, prev_dead = self.stack.pop()
        self._undo(undo)
        self.quiet, self.king_dead = quiet, prev_dead
        self.ply -= 1
        self.turn = -self.turn

    play = push

    def pass_turn(self):
        self.ply += 1
        self.quiet += 1
        self.turn = -self.turn

    # ---------- Хаос ----------
    def chaos_due(self) -> bool:
        return self.ply > 0 and self.ply % CHAOS_EVERY == 0 and self.chaos_done != self.ply

    def chaos_in(self) -> int:
        """Через сколько полуходов вмешается Хаос (от 1 до 4)."""
        return CHAOS_EVERY - (self.ply % CHAOS_EVERY)

    def apply_chaos(self, changes):
        """changes: [(клетка, старый вид, новый вид)]; цвет фигуры сохраняется."""
        for s, _old, new in changes:
            sign = 1 if self.b[s] > 0 else -1
            self.b[s] = sign * new
        self.chaos_done = self.ply

    def is_mate(self, color) -> bool:
        if not self.in_check(color):
            return False
        keep = self.turn
        self.turn = color
        try:
            return not self.legal_moves()
        finally:
            self.turn = keep

    def _chaos_ok(self, changes) -> bool:
        kings = [(s, new) for s, _o, new in changes if new == KING]
        if not kings:
            return True
        saved = [(s, self.b[s]) for s, _o, _n in changes]
        self.apply_chaos_raw(changes)
        try:
            return not any(self.is_mate(1 if self.b[s] > 0 else -1) for s, _ in kings)
        finally:
            for s, v in saved:
                self.b[s] = v

    def apply_chaos_raw(self, changes):
        for s, _old, new in changes:
            self.b[s] = (1 if self.b[s] > 0 else -1) * new

    def random_chaos(self, rng=random):
        """Случайное вмешательство Хаоса: по одной шахматной фигуре каждой стороны превращается в другую.
        Не создаёт второго короля и не создаёт короля, которому сразу мат."""
        def pick(allow_king):
            changes = []
            for color in (1, -1):
                cands = [s for s in range(64) if self.b[s] * color > 0 and abs(self.b[s]) >= PAWN]
                if not cands:
                    continue
                s = rng.choice(cands)
                old = abs(self.b[s])
                has_king = color * KING in self.b
                last_rank = (s >> 3) == (7 if color == 1 else 0)
                opts = [t for t in CHESS_TYPES if t != old and not (t == KING and (has_king or not allow_king))
                        and not (t == PAWN and last_rank)]
                changes.append((s, old, rng.choice(opts)))
            return changes

        for _ in range(30):
            ch = pick(True)
            if self._chaos_ok(ch):
                return ch
        return pick(False)

    # ---------- итог ----------
    def outcome(self):
        if self.king_dead:
            return ("1-0" if self.king_dead == 1 else "0-1"), "kingdead"
        white = any(v > 0 for v in self.b)
        black = any(v < 0 for v in self.b)
        if not black:
            return "1-0", "wipeout"
        if not white:
            return "0-1", "wipeout"
        if self.quiet >= NO_PROGRESS_PLIES:
            return "1/2-1/2", "noprogress"
        return None

    def has_moves(self, color) -> bool:
        keep = self.turn
        self.turn = color
        try:
            return bool(self.legal_moves())
        finally:
            self.turn = keep


# ---------- компьютерный соперник ----------
VALUE = {MAN: 100, DAME: 300, PAWN: 100, KNIGHT: 300, BISHOP: 320, ROOK: 500, QUEEN: 900, KING: 10000}
INF = 10 ** 9


def evaluate(board: Board) -> int:
    score = 0
    for s, pc in enumerate(board.b):
        if not pc:
            continue
        t = abs(pc)
        v = VALUE[t]
        if t in (MAN, PAWN):
            v += (s >> 3 if pc > 0 else 7 - (s >> 3)) * 6
        elif t in (KNIGHT, BISHOP, QUEEN):
            f, r = s & 7, s >> 3
            v += 8 if 2 <= f <= 5 and 2 <= r <= 5 else 0
        score += v if pc > 0 else -v
    return score * board.turn


class _Timeout(Exception):
    pass


class _Search:
    def __init__(self, board, deadline=None):
        self.board, self.deadline, self.nodes = board, deadline, 0

    def negamax(self, depth, alpha, beta):
        self.nodes += 1
        if self.deadline is not None and not self.nodes & 63 and time.monotonic() > self.deadline:
            raise _Timeout()
        bd = self.board
        if bd.king_dead:
            return -VALUE[KING]
        if depth <= 0:
            return evaluate(bd)
        moves = bd.legal_moves()
        if not moves:
            return evaluate(bd)
        moves.sort(key=lambda m: -len(m[1]))
        best = -INF
        for m in moves:
            bd.push(m)
            score = -self.negamax(depth - 1, -beta, -alpha)
            bd.pop()
            if score > best:
                best = score
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best


LEVELS = {1: (1, 0.3, 160), 2: (2, 1.0, 40), 3: (3, 2.5, 0)}


def choose_move(board: Board, level: int = 2, rng=random):
    board = board.copy()
    moves = board.legal_moves()
    if not moves:
        return None
    if len(moves) == 1:
        return moves[0]
    rng.shuffle(moves)
    max_depth, seconds, noise = LEVELS.get(level, LEVELS[2])
    deadline = time.monotonic() + seconds
    search = _Search(board)
    scored = None
    best = moves[0]
    for depth in range(1, max_depth + 1):
        search.deadline = None if depth == 1 else deadline
        try:
            ordered = moves if scored is None else [m for m, _ in scored]
            results = []
            for m in ordered:
                board.push(m)
                score = -search.negamax(depth - 1, -INF, INF)
                board.pop()
                results.append((m, score))
            results.sort(key=lambda x: -x[1])
        except _Timeout:
            break
        scored = results
        best = scored[0][0]
    if scored and noise:
        top = scored[0][1]
        cand = [(m, s) for m, s in scored if s >= top - noise]
        best = rng.choices([m for m, _ in cand], weights=[1.0 + (s - (top - noise)) / noise for _, s in cand])[0]
    return best
