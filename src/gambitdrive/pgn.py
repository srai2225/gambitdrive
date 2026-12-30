"""Reads and writes the games as PGN, the standard text format for chess games."""

from __future__ import annotations

import io
import re
from typing import Iterable, Iterator, List, Optional

import chess
import chess.pgn

from .errors import CorruptDataError

_MOVES_ONLY = dict(headers=False, variations=False, comments=False)

# ---------------------------------------------------------------------------
# Standardizing input
#
# People paste games written in many styles. Before parsing, standardize()
# rewrites the common ones as standard PGN (SAN), in one place, so every
# style is read the same way. Tag lines and comments are left untouched.
#
#   piece symbols        ♘f3  ♞xe4       ->  Nf3  Nxe4
#   lowercase pieces     nf3  qxd5  kd2  ->  Nf3  Qxd5  Kd2
#   castling             0-0  o-o-o      ->  O-O  O-O-O
#   captures             e:d5  N×f3      ->  exd5  Nxf3
#   promotion            e8(Q)  e8/q     ->  e8=Q
#   typographic text     O–O  1–0  ½-½   ->  O-O  1-0  1/2-1/2
#
# Already read by python-chess as they are: long algebraic (Ng1-f3, e2-e4),
# computer notation (e2e4), e8Q, "e.p.", "++", and annotations such as "!?".
# A lowercase "b" is the one ambiguous case (bishop, or a pawn on the b file);
# _Builder settles it move by move, keeping the standard meaning, a pawn, when
# that is legal.
# ---------------------------------------------------------------------------

_SYMBOLS = str.maketrans({
    "♔": "K", "♕": "Q", "♖": "R", "♗": "B", "♘": "N",
    "♙": "",
    "♚": "K", "♛": "Q", "♜": "R", "♝": "B", "♞": "N",
    "♟": "",
    "︎": "", "️": "",          # emoji style selectors after a symbol
    "×": "x",                        # multiplication sign used for captures
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-",
    "−": "-",                        # typographic dashes and the minus sign
    "½": "1/2",                      # the half in a draw
})

# Tag lines and comments, which are kept exactly as written.
_KEEP = re.compile(r"(^\[[^\n]*\]$|\{[^}]*\}|;[^\n]*)", re.MULTILINE)

_MOVE_START = r"(?:^|(?<=[\s.]))"   # a move begins a line, or follows a space or "1."
_REWRITES = [
    # O-O-O before O-O, so the long form is not cut short.
    (re.compile(_MOVE_START + r"[Oo0]-[Oo0]-[Oo0](?![-\w])"), "O-O-O"),
    (re.compile(_MOVE_START + r"[Oo0]-[Oo0](?![-\w])"), "O-O"),
    (re.compile(r"(?<=[a-hKQRBN1-8]):(?=[a-h][1-8])"), "x"),
    (re.compile(r"([a-h][18])[(/]([QRBNqrbn])\)?"), lambda m: f"{m[1]}={m[2].upper()}"),
    # n, q, k and r are not files, so a lowercase one starting a move is a piece.
    (re.compile(_MOVE_START + r"([nqkr])(?=[a-h]?[1-8]?[x-]?[a-h][1-8])"), lambda m: m[1].upper()),
]


def standardize(text: str) -> str:
    """Rewrite common ways of writing moves as standard PGN. See the table above."""
    parts = _KEEP.split(text.translate(_SYMBOLS))
    for i in range(0, len(parts), 2):   # even parts are move text; odd ones are kept as is
        for pattern, replacement in _REWRITES:
            parts[i] = pattern.sub(replacement, parts[i])
    return "".join(parts)


class _Builder(chess.pgn.GameBuilder):
    """Builds games like python-chess does, but also reads a lowercase "b" bishop.

    "bc4" is not a legal pawn move, so python-chess rejects it, though it plainly
    means Bc4. When a move starting with "b" is illegal as written but legal with
    "B", the bishop move is played. When it is legal as written, the standard
    meaning, a pawn on the b file, is kept.
    """

    @staticmethod
    def _bishop_move(board: chess.Board, san: str) -> Optional[chess.Move]:
        if not san.startswith("b"):
            return None
        try:
            board.parse_san(san)
            return None   # legal as written: a pawn move
        except ValueError:
            pass
        try:
            return board.parse_san("B" + san[1:])
        except ValueError:
            return None

    def begin_parse_san(self, board: chess.Board, san: str):
        """python-chess 2 calls this before each move; SKIP means it was played here."""
        move = self._bishop_move(board, san)
        if move is None:
            return None
        self.visit_move(board, move)
        board.push(move)   # the same board the parser reads the next move from
        return chess.pgn.SKIP

    def parse_san(self, board: chess.Board, san: str) -> chess.Move:
        """python-chess 1 reads every move through this method instead."""
        move = self._bishop_move(board, san)
        return move if move is not None else board.parse_san(san)


def write_pgn(boards: Iterable[chess.Board]) -> str:
    """One game per board, moves only: no tag lines.

    Each game ends with its result ("*" while unfinished, or "1-0", "0-1",
    "1/2-1/2"). PGN uses that marker to tell where one game stops and the next
    begins, so it is the one thing kept besides the moves. Games are separated
    by a blank line and read back in file order.

    Takes any iterable, so games can be written as the encoder produces them.
    """
    parts = []
    for board in boards:
        game = chess.pgn.Game.from_board(board)
        parts.append(game.accept(chess.pgn.StringExporter(**_MOVES_ONLY)))
    return "\n\n".join(parts) + "\n"


def read_pgn(text: str) -> Iterator[chess.Board]:
    """Yield every game as a board, in order, one game at a time.

    Each board starts from the game's own starting position and holds its
    moves in move_stack. A game with a custom FEN is read too; the codec then
    refuses it, since only games from the usual start can be decoded.

    First pass: read only the headers of each game and note where it starts.
    That is cheap, and it is enough to put the games in order: if every game
    has a numeric Round header they are sorted by it, so the data survives a
    tool that reorders games; otherwise the order in the file is used.

    Second pass: parse one game at a time, so memory does not grow with the
    number of games.

    The text is standardized first (see standardize()), so a game copied from
    a chess website or written in another common style reads like any other.
    """
    stream = io.StringIO(standardize(text))
    entries = []  # (round, offset)
    while True:
        offset = stream.tell()
        headers = chess.pgn.read_headers(stream)
        if headers is None:
            break
        entries.append((headers.get("Round", ""), offset))

    if not entries:
        raise CorruptDataError("no chess games were found")
    if all(round_.isdigit() for round_, _ in entries):
        entries.sort(key=lambda entry: int(entry[0]))
    return _iter_games(stream, [offset for _, offset in entries])


def _iter_games(stream: io.StringIO, offsets: List[int]) -> Iterator[chess.Board]:
    for number, offset in enumerate(offsets, 1):
        stream.seek(offset)
        game = chess.pgn.read_game(stream, Visitor=_Builder)
        if game is None:
            continue
        if game.errors:
            raise CorruptDataError(f"game {number} could not be read: {game.errors[0]}")
        board = game.board()
        for move in game.mainline_moves():
            board.push(move)
        if board.move_stack:
            yield board
