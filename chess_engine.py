"""Шахматы: правила и простой компьютерный соперник. Только стандартная библиотека Python.

Клетки нумеруются от a1 = 0 до h8 = 63 (клетка = ряд * 8 + колонка).
Фигуры: положительные числа - белые, отрицательные - чёрные (1 пешка, 2 конь, 3 слон, 4 ладья, 5 ферзь, 6 король).
Ход - кортеж (откуда, куда, превращение), превращение: 0 или 2..5 (конь, слон, ладья, ферзь).
"""
import random
import time

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
FILES = "abcdefgh"
P, N, B, R, Q, K = 1, 2, 3, 4, 5, 6
_CHAR_TO_TYPE = {"p": P, "n": N, "b": B, "r": R, "q": Q, "k": K}
_TYPE_TO_CHAR = {v: k for k, v in _CHAR_TO_TYPE.items()}
_LETTER = {N: "N", B: "B", R: "R", Q: "Q", K: "K"}
PROMO_CHARS = {"n": N, "b": B, "r": R, "q": Q}


def sq_name(s: int) -> str:
    return FILES[s & 7] + str((s >> 3) + 1)


def sq_index(name: str) -> int:
    if not isinstance(name, str) or len(name) != 2 or name[0] not in FILES or name[1] not in "12345678":
        raise ValueError(f"плохая клетка: {name!r}")
    return (int(name[1]) - 1) * 8 + FILES.index(name[0])


def uci(m) -> str:
    f, t, p = m
    return sq_name(f) + sq_name(t) + (_TYPE_TO_CHAR[p] if p else "")


# ---------- таблицы ходов ----------

def _on(f, r):
    return 0 <= f < 8 and 0 <= r < 8


KNIGHT = [[] for _ in range(64)]
KING_T = [[] for _ in range(64)]
PAWN_ATT = {1: [[] for _ in range(64)], -1: [[] for _ in range(64)]}   # куда бьёт пешка этого цвета с клетки
RAYS_ORTH = [[] for _ in range(64)]
RAYS_DIAG = [[] for _ in range(64)]
for _s in range(64):
    _f, _r = _s & 7, _s >> 3
    for _df, _dr in ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)):
        if _on(_f + _df, _r + _dr):
            KNIGHT[_s].append((_r + _dr) * 8 + _f + _df)
    for _df in (-1, 0, 1):
        for _dr in (-1, 0, 1):
            if (_df or _dr) and _on(_f + _df, _r + _dr):
                KING_T[_s].append((_r + _dr) * 8 + _f + _df)
    for _c in (1, -1):
        for _df in (-1, 1):
            if _on(_f + _df, _r + _c):
                PAWN_ATT[_c][_s].append((_r + _c) * 8 + _f + _df)
    for _df, _dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        _ray, _x, _y = [], _f + _df, _r + _dr
        while _on(_x, _y):
            _ray.append(_y * 8 + _x)
            _x, _y = _x + _df, _y + _dr
        if _ray:
            RAYS_ORTH[_s].append(_ray)
    for _df, _dr in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        _ray, _x, _y = [], _f + _df, _r + _dr
        while _on(_x, _y):
            _ray.append(_y * 8 + _x)
            _x, _y = _x + _df, _y + _dr
        if _ray:
            RAYS_DIAG[_s].append(_ray)

# какие права на рокировку пропадают, если фигура пошла с клетки или на клетку
CASTLE_MASK = [0xF] * 64
for _sq, _m in ((0, ~2), (7, ~1), (4, ~3), (56, ~8), (63, ~4), (60, ~12)):
    CASTLE_MASK[_sq] = _m & 0xF


class Board:
    def __init__(self, fen: str = START_FEN):
        self.set_fen(fen)

    # ----- позиция -----
    def set_fen(self, fen: str):
        parts = fen.split()
        self.b = [0] * 64
        for i, row in enumerate(parts[0].split("/")):
            r, f = 7 - i, 0
            for ch in row:
                if ch.isdigit():
                    f += int(ch)
                else:
                    self.b[r * 8 + f] = (1 if ch.isupper() else -1) * _CHAR_TO_TYPE[ch.lower()]
                    f += 1
        self.turn = 1 if parts[1] == "w" else -1
        self.castle = 0
        for ch in parts[2]:
            self.castle |= {"K": 1, "Q": 2, "k": 4, "q": 8}.get(ch, 0)
        self.ep = sq_index(parts[3]) if parts[3] != "-" else -1
        self.halfmove = int(parts[4]) if len(parts) > 4 else 0
        self.fullmove = int(parts[5]) if len(parts) > 5 else 1
        self.king = {1: self.b.index(K), -1: self.b.index(-K)}
        self.stack = []
        self.keys = [self._key()]

    def fen(self) -> str:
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
                ch = _TYPE_TO_CHAR[abs(pc)]
                row += ch.upper() if pc > 0 else ch
            rows.append(row + (str(empty) if empty else ""))
        cs = "".join(c for bit, c in ((1, "K"), (2, "Q"), (4, "k"), (8, "q")) if self.castle & bit) or "-"
        ep = sq_name(self.ep) if self.ep != -1 else "-"
        return f"{'/'.join(rows)} {'w' if self.turn == 1 else 'b'} {cs} {ep} {self.halfmove} {self.fullmove}"

    def copy(self) -> "Board":
        c = Board.__new__(Board)
        c.b = self.b[:]
        c.turn, c.castle, c.ep = self.turn, self.castle, self.ep
        c.halfmove, c.fullmove = self.halfmove, self.fullmove
        c.king = dict(self.king)
        c.stack = []
        c.keys = self.keys[:]
        return c

    def _key(self):
        ep = -1   # поле «взятие на проходе» учитываем, только если взятие возможно
        if self.ep != -1:
            for s in PAWN_ATT[-self.turn][self.ep]:
                if self.b[s] == self.turn * P:
                    ep = self.ep
                    break
        return (tuple(self.b), self.turn, self.castle, ep)

    # ----- атаки -----
    def attacked(self, sq: int, by: int) -> bool:
        b = self.b
        for s in PAWN_ATT[-by][sq]:
            if b[s] == by * P:
                return True
        for s in KNIGHT[sq]:
            if b[s] == by * N:
                return True
        for s in KING_T[sq]:
            if b[s] == by * K:
                return True
        bishop, rook, queen = by * B, by * R, by * Q
        for ray in RAYS_DIAG[sq]:
            for s in ray:
                p = b[s]
                if p:
                    if p == bishop or p == queen:
                        return True
                    break
        for ray in RAYS_ORTH[sq]:
            for s in ray:
                p = b[s]
                if p:
                    if p == rook or p == queen:
                        return True
                    break
        return False

    def in_check(self) -> bool:
        return self.attacked(self.king[self.turn], -self.turn)

    # ----- ходы -----
    def pseudo(self):
        b, color, ep = self.b, self.turn, self.ep
        moves = []
        promo_rank = 7 if color == 1 else 0
        for f in range(64):
            pc = b[f]
            if pc * color <= 0:
                continue
            ap = pc * color
            if ap == P:
                fwd = f + 8 * color
                if not b[fwd]:
                    if (fwd >> 3) == promo_rank:
                        moves += [(f, fwd, 5), (f, fwd, 4), (f, fwd, 3), (f, fwd, 2)]
                    else:
                        moves.append((f, fwd, 0))
                        if (f >> 3) == (1 if color == 1 else 6) and not b[fwd + 8 * color]:
                            moves.append((f, fwd + 8 * color, 0))
                for t in PAWN_ATT[color][f]:
                    if b[t] * color < 0 or t == ep:
                        if (t >> 3) == promo_rank:
                            moves += [(f, t, 5), (f, t, 4), (f, t, 3), (f, t, 2)]
                        else:
                            moves.append((f, t, 0))
            elif ap == N:
                for t in KNIGHT[f]:
                    if b[t] * color <= 0:
                        moves.append((f, t, 0))
            elif ap == K:
                for t in KING_T[f]:
                    if b[t] * color <= 0:
                        moves.append((f, t, 0))
                base = 0 if color == 1 else 56
                if f == base + 4:
                    ks, qs = (1, 2) if color == 1 else (4, 8)
                    if (self.castle & ks and not b[base + 5] and not b[base + 6] and b[base + 7] == color * R
                            and not self.attacked(f, -color) and not self.attacked(base + 5, -color)):
                        moves.append((f, base + 6, 0))
                    if (self.castle & qs and not b[base + 3] and not b[base + 2] and not b[base + 1]
                            and b[base] == color * R
                            and not self.attacked(f, -color) and not self.attacked(base + 3, -color)):
                        moves.append((f, base + 2, 0))
            else:
                if ap == B or ap == Q:
                    rays = RAYS_DIAG[f]
                    for ray in rays:
                        for t in ray:
                            tp = b[t]
                            if not tp:
                                moves.append((f, t, 0))
                            else:
                                if tp * color < 0:
                                    moves.append((f, t, 0))
                                break
                if ap == R or ap == Q:
                    for ray in RAYS_ORTH[f]:
                        for t in ray:
                            tp = b[t]
                            if not tp:
                                moves.append((f, t, 0))
                            else:
                                if tp * color < 0:
                                    moves.append((f, t, 0))
                                break
        return moves

    def push(self, m):
        f, t, p = m
        b, color = self.b, self.turn
        pc, cap = b[f], b[t]
        ap = pc * color
        ep_sq = -1
        if ap == P and t == self.ep and not cap and (f ^ t) & 7:   # взятие на проходе
            ep_sq = t - 8 * color
            cap = b[ep_sq]
            b[ep_sq] = 0
        self.stack.append((f, t, pc, cap, self.castle, self.ep, self.halfmove, ep_sq))
        b[t] = color * p if p else pc
        b[f] = 0
        if ap == K:
            self.king[color] = t
            if t - f == 2:
                b[f + 1], b[f + 3] = b[f + 3], 0
            elif f - t == 2:
                b[f - 1], b[f - 4] = b[f - 4], 0
        self.castle &= CASTLE_MASK[f] & CASTLE_MASK[t]
        self.ep = (f + t) >> 1 if ap == P and (t - f == 16 or f - t == 16) else -1
        self.halfmove = 0 if (ap == P or cap) else self.halfmove + 1
        if color == -1:
            self.fullmove += 1
        self.turn = -color

    def pop(self):
        f, t, pc, cap, castle, ep, half, ep_sq = self.stack.pop()
        color = -self.turn
        self.turn = color
        b = self.b
        b[f] = pc
        if ep_sq != -1:
            b[t] = 0
            b[ep_sq] = cap
        else:
            b[t] = cap
        if pc * color == K:
            self.king[color] = f
            if t - f == 2:
                b[f + 3], b[f + 1] = b[f + 1], 0
            elif f - t == 2:
                b[f - 4], b[f - 1] = b[f - 1], 0
        self.castle, self.ep, self.halfmove = castle, ep, half
        if color == -1:
            self.fullmove -= 1

    def play(self, m):
        """push + запоминаем позицию для правила повторений"""
        self.push(m)
        self.keys.append(self._key())

    def unplay(self):
        self.keys.pop()
        self.pop()

    def legal_moves(self):
        out, color = [], self.turn
        for m in self.pseudo():
            self.push(m)
            if not self.attacked(self.king[color], -color):
                out.append(m)
            self.pop()
        return out

    def has_legal_moves(self) -> bool:
        color = self.turn
        for m in self.pseudo():
            self.push(m)
            ok = not self.attacked(self.king[color], -color)
            self.pop()
            if ok:
                return True
        return False

    def find_move(self, f: int, t: int, promo: int):
        for m in self.legal_moves():
            if m[0] == f and m[1] == t and m[2] == promo:
                return m
        return None

    # ----- запись хода и итог партии -----
    def san(self, m) -> str:
        f, t, p = m
        b = self.b
        ap = abs(b[f])
        if ap == K and abs(t - f) == 2:
            s = "O-O" if t > f else "O-O-O"
        else:
            cap = b[t] != 0 or (ap == P and t == self.ep and (f ^ t) & 7)
            if ap == P:
                s = (FILES[f & 7] + "x" if cap else "") + sq_name(t)
                if p:
                    s += "=" + _LETTER[p]
            else:
                s = _LETTER[ap]
                others = [x[0] for x in self.legal_moves() if x[1] == t and x[0] != f and abs(b[x[0]]) == ap]
                if others:
                    if all((o & 7) != (f & 7) for o in others):
                        s += FILES[f & 7]
                    elif all((o >> 3) != (f >> 3) for o in others):
                        s += str((f >> 3) + 1)
                    else:
                        s += sq_name(f)
                if cap:
                    s += "x"
                s += sq_name(t)
        self.push(m)
        if self.in_check():
            s += "+" if self.has_legal_moves() else "#"
        self.pop()
        return s

    def insufficient_material(self) -> bool:
        minors = []
        for s in range(64):
            ap = abs(self.b[s])
            if ap in (P, R, Q):
                return False
            if ap in (N, B):
                minors.append((ap, s))
        if len(minors) <= 1:
            return True
        if all(ap == B for ap, _ in minors):
            return len({((s >> 3) + (s & 7)) & 1 for _, s in minors}) == 1
        return False

    def outcome(self):
        """None, если партия идёт; иначе (результат, причина). Результат: '1-0', '0-1', '1/2-1/2'."""
        if not self.has_legal_moves():
            if self.in_check():
                return ("0-1" if self.turn == 1 else "1-0"), "checkmate"
            return "1/2-1/2", "stalemate"
        if self.insufficient_material():
            return "1/2-1/2", "insufficient"
        if self.halfmove >= 100:
            return "1/2-1/2", "fifty"
        if self.keys and self.keys.count(self.keys[-1]) >= 3:
            return "1/2-1/2", "repetition"
        return None


# ---------- компьютерный соперник ----------

VALUE = {P: 100, N: 320, B: 330, R: 500, Q: 900, K: 0}
MATE = 100000
INF = 10 ** 9

_PST_ROWS = {   # таблицы «Simplified Evaluation Function»: первая строка - 8-я горизонталь, с точки зрения белых
    P: [0, 0, 0, 0, 0, 0, 0, 0, 50, 50, 50, 50, 50, 50, 50, 50, 10, 10, 20, 30, 30, 20, 10, 10,
        5, 5, 10, 25, 25, 10, 5, 5, 0, 0, 0, 20, 20, 0, 0, 0, 5, -5, -10, 0, 0, -10, -5, 5,
        5, 10, 10, -20, -20, 10, 10, 5, 0, 0, 0, 0, 0, 0, 0, 0],
    N: [-50, -40, -30, -30, -30, -30, -40, -50, -40, -20, 0, 0, 0, 0, -20, -40, -30, 0, 10, 15, 15, 10, 0, -30,
        -30, 5, 15, 20, 20, 15, 5, -30, -30, 0, 15, 20, 20, 15, 0, -30, -30, 5, 10, 15, 15, 10, 5, -30,
        -40, -20, 0, 5, 5, 0, -20, -40, -50, -40, -30, -30, -30, -30, -40, -50],
    B: [-20, -10, -10, -10, -10, -10, -10, -20, -10, 0, 0, 0, 0, 0, 0, -10, -10, 0, 5, 10, 10, 5, 0, -10,
        -10, 5, 5, 10, 10, 5, 5, -10, -10, 0, 10, 10, 10, 10, 0, -10, -10, 10, 10, 10, 10, 10, 10, -10,
        -10, 5, 0, 0, 0, 0, 5, -10, -20, -10, -10, -10, -10, -10, -10, -20],
    R: [0, 0, 0, 0, 0, 0, 0, 0, 5, 10, 10, 10, 10, 10, 10, 5, -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5, -5, 0, 0, 0, 0, 0, 0, -5, -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5, 0, 0, 0, 5, 5, 0, 0, 0],
    Q: [-20, -10, -10, -5, -5, -10, -10, -20, -10, 0, 0, 0, 0, 0, 0, -10, -10, 0, 5, 5, 5, 5, 0, -10,
        -5, 0, 5, 5, 5, 5, 0, -5, 0, 0, 5, 5, 5, 5, 0, -5, -10, 5, 5, 5, 5, 5, 0, -10,
        -10, 0, 5, 0, 0, 0, 0, -10, -20, -10, -10, -5, -5, -10, -10, -20],
    K: [-30, -40, -40, -50, -50, -40, -40, -30, -30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30, -30, -40, -40, -50, -50, -40, -40, -30,
        -20, -30, -30, -40, -40, -30, -30, -20, -10, -20, -20, -20, -20, -20, -20, -10,
        20, 20, 0, 0, 0, 0, 20, 20, 20, 30, 10, 0, 0, 10, 30, 20],
}
_KING_END = [-50, -40, -30, -20, -20, -30, -40, -50, -30, -20, -10, 0, 0, -10, -20, -30,
             -30, -10, 20, 30, 30, 20, -10, -30, -30, -10, 30, 40, 40, 30, -10, -30,
             -30, -10, 30, 40, 40, 30, -10, -30, -30, -10, 20, 30, 30, 20, -10, -30,
             -30, -30, 0, 0, 0, 0, -30, -30, -50, -30, -30, -30, -30, -30, -30, -50]


def _tables(rows):
    white = [rows[(7 - (s >> 3)) * 8 + (s & 7)] for s in range(64)]
    black = [rows[(s >> 3) * 8 + (s & 7)] for s in range(64)]
    return white, black


PST_W, PST_B = {}, {}
for _pt, _rows in _PST_ROWS.items():
    PST_W[_pt], PST_B[_pt] = _tables(_rows)
KEND_W, KEND_B = _tables(_KING_END)


def evaluate(board: Board) -> int:
    """Оценка в сотых долях пешки с точки зрения того, чей ход."""
    b = board.b
    score, material = 0, 0
    for s in range(64):
        pc = b[s]
        if pc:
            ap = pc if pc > 0 else -pc
            if ap > P and ap < K:
                material += VALUE[ap]
    endgame = material <= 2600
    for s in range(64):
        pc = b[s]
        if not pc:
            continue
        if pc > 0:
            if pc == K and endgame:
                score += KEND_W[s]
            else:
                score += VALUE[pc] + PST_W[pc][s]
        else:
            ap = -pc
            if ap == K and endgame:
                score -= KEND_B[s]
            else:
                score -= VALUE[ap] + PST_B[ap][s]
    return score * board.turn


class _Timeout(Exception):
    pass


class _Search:
    def __init__(self, board: Board, deadline):
        self.board, self.deadline, self.nodes = board, deadline, 0

    def _tick(self):
        self.nodes += 1
        if self.deadline and not self.nodes & 511 and time.monotonic() > self.deadline:
            raise _Timeout

    def _order(self, moves):
        b = self.board.b

        def key(m):
            v = VALUE[abs(b[m[1]])] * 10 - VALUE[abs(b[m[0]])] if b[m[1]] else 0
            return -(v + (VALUE[m[2]] * 10 if m[2] else 0))
        moves.sort(key=key)
        return moves

    def quiesce(self, alpha, beta, depth):
        self._tick()
        board = self.board
        stand = evaluate(board)
        if stand >= beta:
            return stand
        if stand > alpha:
            alpha = stand
        if depth <= 0:
            return stand
        color, b = board.turn, board.b
        caps = [m for m in board.pseudo() if b[m[1]] or m[2] == Q]
        for m in self._order(caps):
            board.push(m)
            if board.attacked(board.king[color], -color):
                board.pop()
                continue
            score = -self.quiesce(-beta, -alpha, depth - 1)
            board.pop()
            if score >= beta:
                return score
            if score > alpha:
                alpha = score
        return alpha

    def negamax(self, depth, alpha, beta, ply):
        self._tick()
        board = self.board
        color = board.turn
        if board.halfmove >= 100:
            return 0
        check = board.attacked(board.king[color], -color)
        if check and ply < 10:
            depth += 1
        if depth <= 0:
            return self.quiesce(alpha, beta, 4)
        best, legal = -INF, 0
        for m in self._order(board.pseudo()):
            board.push(m)
            if board.attacked(board.king[color], -color):
                board.pop()
                continue
            legal += 1
            score = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
            board.pop()
            if score > best:
                best = score
                if best > alpha:
                    alpha = best
                    if alpha >= beta:
                        break
        if not legal:
            return -MATE + ply if check else 0
        return best


# уровень: (макс. глубина, секунд на ход, случайный разброс оценки в сотых пешки)
LEVELS = {1: (1, 0.4, 150), 2: (3, 1.2, 30), 3: (6, 3.0, 0)}


def choose_move(board: Board, level: int = 2, rng=random):
    """Выбирает ход для стороны, чей сейчас ход. Работает с копией: переданную доску не меняет."""
    board = board.copy()
    moves = board.legal_moves()
    if not moves:
        return None
    if len(moves) == 1:
        return moves[0]
    max_depth, seconds, noise = LEVELS.get(level, LEVELS[2])
    if level == 3 and board.fullmove <= 3:    # в дебюте не повторяемся: небольшой разброс
        max_depth, seconds, noise = 3, 1.0, 25
    deadline = time.monotonic() + seconds
    search = _Search(board, None)
    best_move, scored = moves[0], None
    for depth in range(1, max_depth + 1):
        search.deadline = None if depth == 1 else deadline
        try:
            ordered = search._order(moves[:]) if scored is None else [m for m, _ in scored]
            results, alpha = [], -INF
            for m in ordered:
                board.play(m)
                oc = board.outcome()
                if oc and oc[1] in ("repetition", "fifty", "insufficient", "stalemate"):
                    score = 0     # ничья по правилам: оцениваем как 0, а не по материалу
                elif oc:
                    score = MATE
                else:
                    score = -search.negamax(depth - 1, -INF, -(alpha if not noise else -INF), 1)
                board.unplay()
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
