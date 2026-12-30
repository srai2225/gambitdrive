"""Replays games move by move, for the board viewer in the web app.

For every move it records the position after it, plus the choice the move made
and how many choices there were. Those are exactly the digits and bases the
codec reads when decoding, so the viewer can show what each move stored. Each
game also reports how many choices there were where it ended (choice 0 ends a
game), which is the step between it and the next game.
"""

from __future__ import annotations

from typing import Iterable, List

from .codec import Game, choice_of, end_choices, start_and_moves
from .errors import CorruptDataError


def replay(games: Iterable[Game]) -> List[dict]:
    out = []
    for number, game in enumerate(games, 1):
        board, moves = start_and_moves(game, number)
        start = board.board_fen()
        plies = []
        for move in moves:
            choice, choices = choice_of(board, move, number)
            plies.append({"san": board.san(move), "uci": move.uci(),
                          "choice": choice, "choices": choices})
            board.push(move)
            plies[-1]["board"] = board.board_fen()
        out.append({"start": start, "plies": plies, "result": board.result(),
                    "end_choices": end_choices(board)})
    if not out:
        raise CorruptDataError("no chess games with moves were found")
    return out
