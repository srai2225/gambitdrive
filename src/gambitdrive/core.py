"""The two operations everything else calls: bytes to PGN, and PGN to bytes.

    data --pack--> payload + flags --iter_games--> games --write_pgn--> PGN text
    PGN text --read_pgn--> games --games_to_bytes--> payload + flags --unpack--> data

Games flow through one at a time in both directions, so memory stays close to
the size of the PGN text instead of growing with every board position.
"""

from __future__ import annotations

from typing import NamedTuple

from . import codec, container, pgn
from .codec import DEFAULT_MAX_PLIES, EncodeStats
from .container import Unpacked
from .errors import CorruptDataError


class Encoded(NamedTuple):
    pgn: str
    stats: EncodeStats
    payload_bytes: int


def encode(data: bytes, name: str = "", max_plies: int = DEFAULT_MAX_PLIES) -> Encoded:
    # Empty data with no name is the number 0, which takes zero moves. A PGN with
    # no moves cannot be told apart from text that is not chess at all, so refuse it.
    if not data and not name:
        raise ValueError("nothing to encode: the input is empty")
    payload, flags = container.pack(data, name)
    stats = EncodeStats()
    text = pgn.write_pgn(codec.iter_games(payload, flags, stats, max_plies))
    return Encoded(text, stats, len(payload))


def decode(pgn_text: str) -> Unpacked:
    """Decode any PGN of legal games, including games GambitDrive never made.

    Raises CorruptDataError only for illegal moves, or for text without a single
    chess move (python-chess skips words it does not recognise, so plain prose
    would otherwise "decode" to nothing).
    """
    found = False

    def games():
        nonlocal found
        for game in pgn.read_pgn(pgn_text):
            found = True
            yield game

    payload, flags = codec.games_to_bytes(games())
    if not found:
        raise CorruptDataError("no chess moves were found")
    return container.unpack(payload, flags)
