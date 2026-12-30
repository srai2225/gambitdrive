"""Replays games move by move, for the board viewer in the web app.

For every move it records the position after it, plus the move's index among
the sorted legal moves (the "digit") and how many legal moves there were (the
"base"). That pair is exactly what the codec reads when decoding, so the viewer
can show which choice each move made and how many bits it stored.
"""

from __future__ import annotations

from typing import Iterable, List

import chess

from .codec import Game, _start_and_moves, candidate_moves
from .errors import CorruptDataError


def replay(games: Iterable[Game]) -> List[dict]:
    out = []
    for game_number, game in enumerate(games, 1):
        board, moves = _start_and_moves(game)
        start = board.board_fen()
        plies = []
        for move in moves:
            candidates = candidate_moves(board)
            if move not in candidates:
                raise CorruptDataError(f"game {game_number}: {move.uci()} is not playable here")
            plies.append({
                "san": board.san(move),
                "uci": move.uci(),
                "digit": candidates.index(move),
                "base": len(candidates),
            })
            board.push(move)
            plies[-1]["board"] = board.board_fen()
        out.append({"start": start, "plies": plies, "result": board.result()})
    if not out:
        raise CorruptDataError("no chess games with moves were found")
    return out
