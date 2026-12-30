"""The two operations everything else calls: bytes to PGN, and PGN to bytes.

    data --iter_games--> games --write_pgn--> PGN text
    PGN text --read_pgn--> games --games_to_bytes--> data

Nothing is added to the data: no header, no compression and no file name. Each
of those would be a second way to read the same moves, and every message is
already taken by the first, so two different games would decode the same. The
file type is recognised from the decoded bytes instead (see filetype.py).

Games flow through one at a time in both directions, so memory stays close to
the size of the PGN text instead of growing with every board position.
"""

from __future__ import annotations

from typing import NamedTuple

from . import codec, pgn
from .codec import EncodeStats
from .errors import CorruptDataError


class Encoded(NamedTuple):
    pgn: str
    stats: EncodeStats


def encode(data: bytes) -> Encoded:
    # Empty data is the number 0, which takes zero moves. A PGN with no moves
    # cannot be told apart from text that is not chess at all, so refuse it.
    if not data:
        raise ValueError("nothing to encode: the input is empty")
    stats = EncodeStats()
    text = pgn.write_pgn(codec.iter_games(data, stats))
    return Encoded(text, stats)


def decode(pgn_text: str) -> bytes:
    """Decode any PGN of legal games from the usual start, including ones GambitDrive never made.

    Raises CorruptDataError for illegal moves, moves after a game was over, games
    from a custom position, or text without a single chess move (python-chess
    skips words it does not recognise, so plain prose would otherwise "decode"
    to nothing).
    """
    found = False

    def games():
        nonlocal found
        for game in pgn.read_pgn(pgn_text):
            found = True
            yield game

    data = codec.games_to_bytes(games())
    if not found:
        raise CorruptDataError("no chess moves were found")
    return data
