"""Turns bytes into legal chess moves and back, using as few moves as possible.

Mixed radix
-----------
In every position there are some number of legal moves, call it b. Sort them
the same way every time, then treat a number N as digits in a changing base:

    digit = N % b      -> play the move at index `digit`
    N     = N // b     -> carry on with what is left

Each move stores log2(b) bits, all the information the position can hold. The
simpler power-of-2 method uses only 2^k of the moves and stores floor(log2(b))
bits. EncodeStats reports both over the same positions.

Decoding replays the games, finds each move's index among the sorted legal
moves, and rebuilds N from the digits.

Layout of the payload
---------------------
    [ full block ][ full block ] ... [ final segment ]
      256 bytes     256 bytes         0 to 255 bytes + 2 flag bits

Full blocks keep large files fast. Dividing one giant integer would take time
proportional to its size on every move, so total time would grow with the
square of the file size. Each 256-byte block is its own small integer instead.
The encoder plays moves for a block until the product of the move counts it
used, its capacity, reaches 2^2048: then every possible block value fits. The
decoder tracks the same product and closes the block at the same move, so no
boundary marker is needed. The cost is under one move per block.

The final segment is stored exactly, with no padding. Its bytes are numbered
bijectively: every byte string, of every length, gets its own number:

    b""          -> 0
    b"\\x00".."\\xff" -> 1..256
    two bytes    -> 257..65792, and so on

so the length is part of the number and nothing else needs to be stored. The
two flag bits (see container.py) ride along in the lowest bits:

    N = number(final bytes) * 4 + flags

and the encoder plays moves only while N > 0. That is why "hi" needs just 4
moves, the minimum: 2 bytes have 65,536 possible values, and 3 moves can make
at most about 20 * 20 * 30 = 12,000 different games.

The final segment can never be mistaken for a full block: it is below
4 * 256^255 * 1.004, about 2^2042, and one more move multiplies capacity by at
most 218, so its capacity stays under 2^2048.

Any game decodes
----------------
Every legal sequence of moves maps to some number, so any legal game decodes
to some bytes, including games GambitDrive never made and games that start
from a custom position. A full block whose digits exceed 2^2048 (impossible
for our own output) is reduced modulo 2^2048 rather than rejected. Only
illegal moves fail, because they cannot be replayed at all.

Games that end
--------------
After checkmate, stalemate, insufficient material, fivefold repetition, the
75-move rule, or max_plies, the encoder starts a fresh game. Game boundaries
carry no data, so the decoder reads all games as one continuous stream.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Iterator, List, Sequence, Tuple, Union

import chess

from .container import FLAG_BITS
from .errors import CorruptDataError

DEFAULT_MAX_PLIES = 200
BLOCK_BYTES = 256
BLOCK_CAPACITY = 1 << (8 * BLOCK_BYTES)
FLAG_MASK = (1 << FLAG_BITS) - 1

Game = Union[chess.Board, Sequence[chess.Move]]


def candidate_moves(board: chess.Board) -> List[chess.Move]:
    """All legal moves, in a fixed order both sides can reproduce.

    Sorting by UCI text ("e2e4", "e7e8q", ...) is deterministic and unique: no
    two legal moves share a UCI string, promotions included.
    """
    return sorted(board.legal_moves, key=lambda move: move.uci())


def number_of(data: bytes) -> int:
    """Bijective number of a byte string: the count of shorter strings plus its value."""
    shorter = (256 ** len(data) - 1) // 255
    return shorter + int.from_bytes(data, "big")


def bytes_of(n: int) -> bytes:
    """Inverse of number_of: every n >= 0 is exactly one byte string."""
    length, shorter = 0, 0
    while n >= shorter * 256 + 1:     # shorter * 256 + 1 strings are shorter than length + 1
        shorter = shorter * 256 + 1
        length += 1
    return (n - shorter).to_bytes(length, "big")


@dataclass
class EncodeStats:
    plies: int = 0
    games: int = 0
    bits_stored: float = 0.0      # sum of log2(b): what mixed radix achieves
    bits_power_of_two: int = 0    # sum of floor(log2(b)): the naive method, same positions

    @property
    def bits_per_ply(self) -> float:
        return self.bits_stored / self.plies if self.plies else 0.0

    @property
    def gain_over_power_of_two(self) -> float:
        """How much more mixed radix stores than power-of-2, as a fraction."""
        if not self.bits_power_of_two:
            return 0.0
        return self.bits_stored / self.bits_power_of_two - 1


def iter_games(payload: bytes, flags: int, stats: EncodeStats,
               max_plies: int = DEFAULT_MAX_PLIES) -> Iterator[chess.Board]:
    """Encode a payload and its flag bits, yielding each board as its game finishes.

    Yielding one game at a time keeps memory flat: a finished game can be
    written out and forgotten. stats is filled in as the games are produced.
    """
    if not 0 <= flags <= FLAG_MASK:
        raise ValueError(f"flags must fit in {FLAG_BITS} bits")
    if max_plies < 1:
        raise ValueError("max_plies must be at least 1")

    full = len(payload) - len(payload) % BLOCK_BYTES
    board = chess.Board()

    def segments():
        for start in range(0, full, BLOCK_BYTES):
            yield int.from_bytes(payload[start:start + BLOCK_BYTES], "big"), True
        yield (number_of(payload[full:]) << FLAG_BITS) | flags, False

    for n, is_block in segments():
        capacity = 1
        while capacity < BLOCK_CAPACITY if is_block else n > 0:
            moves = candidate_moves(board)
            base = len(moves)
            n, digit = divmod(n, base)
            board.push(moves[digit])
            capacity *= base

            stats.plies += 1
            stats.bits_stored += math.log2(base)
            stats.bits_power_of_two += base.bit_length() - 1  # floor(log2(base))

            if board.is_game_over() or board.ply() >= max_plies:
                stats.games += 1
                yield board
                board = chess.Board()

    if board.move_stack:
        stats.games += 1
        yield board


def bytes_to_games(payload: bytes, flags: int = 0, max_plies: int = DEFAULT_MAX_PLIES):
    """Encode a payload as a list of games. Returns (boards, stats)."""
    stats = EncodeStats()
    games = list(iter_games(payload, flags, stats, max_plies))
    return games, stats


def _horner(digits: Sequence[Tuple[int, int]]) -> int:
    """Rebuild a number from (digit, base) pairs, least significant first."""
    n = 0
    for digit, base in reversed(digits):
        n = n * base + digit
    return n


def digits_to_block(digits: Sequence[Tuple[int, int]]) -> bytes:
    """One full block from its digits. Reduced mod 2^2048 so any game decodes."""
    return (_horner(digits) % BLOCK_CAPACITY).to_bytes(BLOCK_BYTES, "big")


def digits_to_final(digits: Sequence[Tuple[int, int]]) -> Tuple[bytes, int]:
    """The final segment and the flag bits from its digits."""
    n = _horner(digits)
    return bytes_of(n >> FLAG_BITS), n & FLAG_MASK


def _start_and_moves(game: Game):
    if isinstance(game, chess.Board):
        return game.root(), list(game.move_stack)
    return chess.Board(), list(game)


def games_to_bytes(games: Iterable[Game]) -> Tuple[bytes, int]:
    """Decode games into (payload, flags).

    A game is either a chess.Board (replayed from its starting position, which
    may be a custom one) or a sequence of moves from the normal start.
    """
    out = bytearray()
    digits: List[Tuple[int, int]] = []
    capacity = 1

    for game_number, game in enumerate(games, 1):
        board, moves = _start_and_moves(game)
        for move in moves:
            candidates = candidate_moves(board)
            try:
                digit = candidates.index(move)
            except ValueError:
                raise CorruptDataError(
                    f"game {game_number}: {move.uci()} is not a legal move"
                ) from None
            digits.append((digit, len(candidates)))
            capacity *= len(candidates)
            board.push(move)

            if capacity >= BLOCK_CAPACITY:
                out += digits_to_block(digits)
                digits, capacity = [], 1

    final, flags = digits_to_final(digits)
    return bytes(out) + final, flags
