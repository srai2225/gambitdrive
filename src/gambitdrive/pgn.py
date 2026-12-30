"""Reads and writes the games as PGN, the standard text format for chess games."""

from __future__ import annotations

import io
from typing import Iterable, Iterator, List

import chess
import chess.pgn

from .errors import CorruptDataError

_MOVES_ONLY = dict(headers=False, variations=False, comments=False)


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

    Each board starts from the game's own starting position (normally the
    usual one, but a custom FEN works too) and holds its moves in move_stack.

    First pass: read only the headers of each game and note where it starts.
    That is cheap, and it is enough to put the games in order: if every game
    has a numeric Round header they are sorted by it, so the data survives a
    tool that reorders games; otherwise the order in the file is used.

    Second pass: parse one game at a time, so memory does not grow with the
    number of games.
    """
    stream = io.StringIO(text)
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
        game = chess.pgn.read_game(stream)
        if game is None:
            continue
        if game.errors:
            raise CorruptDataError(f"game {number} could not be read: {game.errors[0]}")
        board = game.board()
        for move in game.mainline_moves():
            board.push(move)
        if board.move_stack:
            yield board
