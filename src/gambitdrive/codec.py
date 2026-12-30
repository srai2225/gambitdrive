"""Turns bytes into legal chess games and back, one to one.

One to one
----------
Every byte string has exactly one set of games, and every set of legal games
decodes to exactly one byte string. Two different games never give the same
message, and encoding what a game decodes to gives back that same game.

The data as one number
----------------------
The bytes become one number N, numbered so that every byte string of every
length has its own number (see number_of). The whole file is one number: cutting
it into fixed-size blocks would be faster, but a game GambitDrive did not write
can hold more than a block allows, and two such games would then share a block.

Moves as choices
----------------
The games spend N one choice at a time. With b legal moves in a position,
sorted by their UCI text ("e2e4", ...):

    a game's first move:    b choices, 1 to b: the moves (a game is never empty)
    any later position:     b + 1 choices: 0 ends the game, 1 to b are the moves
    a game that is over:    1 choice, 0: it ends and the next game starts

Each choice is a digit in a base that changes with the position (r choices):

    first move:   N = choice + r * rest,   choice from 1 to r
    later:        N = choice + r * rest,   choice from 0 to r - 1

and the encoder carries on with `rest` while it is above 0. Why it is one to one:

  * No move is a zero that adds nothing, the way the zeros in 0042 add nothing
    to 42. Every move is choice 1 or more, so every move, the last included,
    changes N.
  * Where a game ends is a choice too, so the same moves split into games
    differently give different numbers.
  * Choice 0 is never the last step: it leaves N = r * rest with rest above 0,
    so another game always follows. The last step is always a move.

Each step stores log2(r) bits: every legal move is used, not only a power of 2
of them. EncodeStats compares the two over the same positions. Decoding replays
the games, finds every choice, and rebuilds N.

Games that are over
-------------------
Checkmate and stalemate leave no moves. Insufficient material, fivefold
repetition and the 75-move rule end a game by themselves under the rules of
chess, so they count as over too. A game that goes on after that is refused.

Only games from the usual starting position decode. Those already use every
number, so a game from a custom position has none left.

Time
----
Every step divides the whole number, so encoding time grows with the square of
the file size. Decoding splits the steps in halves and multiplies the halves'
numbers together, which is much faster for large files.
"""

from __future__ import annotations

import math
from array import array
from dataclasses import dataclass
from typing import Iterable, Iterator, List, Sequence, Tuple, Union

import chess

from .errors import CorruptDataError

Game = Union[chess.Board, Sequence[chess.Move]]
Step = Tuple[int, int]   # (choice, number of choices)

_ENDED_BY = {
    chess.Termination.CHECKMATE: "checkmate",
    chess.Termination.STALEMATE: "stalemate",
    chess.Termination.INSUFFICIENT_MATERIAL: "insufficient material",
    chess.Termination.SEVENTYFIVE_MOVES: "the 75-move rule",
    chess.Termination.FIVEFOLD_REPETITION: "fivefold repetition",
}


def candidate_moves(board: chess.Board) -> List[chess.Move]:
    """All legal moves, in a fixed order both sides can reproduce.

    Sorting by UCI text ("e2e4", "e7e8q", ...) is deterministic and unique: no
    two legal moves share a UCI string, promotions included.
    """
    return sorted(board.legal_moves, key=lambda move: move.uci())


def playable_moves(board: chess.Board) -> List[chess.Move]:
    """The moves a game can go on with: none once it is over."""
    moves = candidate_moves(board)
    if moves and (board.is_insufficient_material() or board.is_seventyfive_moves()
                  or board.is_fivefold_repetition()):
        return []
    return moves


def _shorter(length: int) -> int:
    """How many byte strings are shorter than `length`: 1 + 256 + 256^2 + ..."""
    return ((1 << (8 * length)) - 1) // 255


def number_of(data: bytes) -> int:
    """Bijective number of a byte string: the count of shorter strings plus its value.

        b""              -> 0
        b"\\x00".."\\xff"  -> 1..256
        two bytes        -> 257..65792, and so on
    """
    return _shorter(len(data)) + int.from_bytes(data, "big")


def bytes_of(n: int) -> bytes:
    """Inverse of number_of: every n >= 0 is exactly one byte string."""
    # Strings of length L have the numbers _shorter(L) up to _shorter(L + 1) - 1.
    # (bit_length + 7) // 8 is never too short, and at most one too long.
    length = (n.bit_length() + 7) // 8
    while length and _shorter(length) > n:
        length -= 1
    return (n - _shorter(length)).to_bytes(length, "big")


@dataclass
class EncodeStats:
    plies: int = 0
    games: int = 0
    bits_stored: float = 0.0      # sum of log2(choices): what mixed radix achieves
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


def iter_games(data: bytes, stats: EncodeStats) -> Iterator[chess.Board]:
    """Encode data, yielding each board as its game finishes.

    Yielding one game at a time keeps memory flat: a finished game can be
    written out and forgotten. stats is filled in as the games are produced.
    """
    n = number_of(data)
    board = chess.Board()
    while n > 0:
        if board.move_stack:
            moves = playable_moves(board)
            choices = len(moves) + 1
            n, choice = divmod(n, choices)
        else:
            moves = candidate_moves(board)
            choices = len(moves)
            n, choice = divmod(n - 1, choices)
            choice += 1
        stats.bits_stored += math.log2(choices)

        if choice == 0:   # end this game; n is still above 0, so another follows
            stats.games += 1
            yield board
            board = chess.Board()
            continue
        board.push(moves[choice - 1])
        stats.plies += 1
        stats.bits_power_of_two += len(moves).bit_length() - 1   # floor(log2(b))

    if board.move_stack:
        stats.games += 1
        yield board


def bytes_to_games(data: bytes):
    """Encode data as a list of games. Returns (boards, stats)."""
    stats = EncodeStats()
    games = list(iter_games(data, stats))
    return games, stats


def start_and_moves(game: Game, number: int = 1) -> Tuple[chess.Board, List[chess.Move]]:
    """A game's starting board and its moves. Refuses a custom starting position."""
    if isinstance(game, chess.Board):
        board, moves = game.root(), list(game.move_stack)
    else:
        board, moves = chess.Board(), list(game)
    if board.chess960 or board.fen() != chess.STARTING_FEN:
        raise CorruptDataError(
            f"game {number} starts from a custom position; only games from the "
            "usual starting position can be decoded"
        )
    return board, moves


def choice_of(board: chess.Board, move: chess.Move, number: int = 1) -> Step:
    """The choice a move makes in this position, and how many choices there were."""
    first = not board.move_stack
    options = candidate_moves(board) if first else playable_moves(board)
    try:
        index = options.index(move)
    except ValueError:
        raise CorruptDataError(_unplayable(board, move, number)) from None
    return index + 1, len(options) + (0 if first else 1)


def end_choices(board: chess.Board) -> int:
    """How many choices there are where a game ends: choice 0 is the ending."""
    return len(playable_moves(board)) + 1


def _unplayable(board: chess.Board, move: chess.Move, number: int) -> str:
    outcome = board.outcome()
    if outcome is not None and board.is_legal(move):
        reason = _ENDED_BY.get(outcome.termination, "the rules of chess")
        return f"game {number} goes on after it was over ({reason}), so it cannot be decoded"
    return f"game {number}: {move.uci()} is not a legal move"


def steps_of(games: Iterable[Game]) -> Iterator[Step]:
    """Every choice the games make, in order, including each game's ending."""
    previous = None
    for number, game in enumerate(games, 1):
        if not (game.move_stack if isinstance(game, chess.Board) else game):
            continue   # a game with no moves holds nothing
        board, moves = start_and_moves(game, number)
        if previous is not None:
            yield 0, end_choices(previous)
        for move in moves:
            yield choice_of(board, move, number)
            board.push(move)
        previous = board


def value_of(steps: Iterable[Step]) -> int:
    """The number N that a list of steps spells."""
    choices, bases = array("H"), array("H")
    for choice, base in steps:
        choices.append(choice)
        bases.append(base)
    return _value(choices, bases, 0, len(choices))[0]


def _value(choices: array, bases: array, lo: int, hi: int) -> Tuple[int, int]:
    """Value of steps lo..hi (the first one least significant), and their base.

    Rebuilding N one step at a time multiplies the whole number on every step,
    which takes time growing with the square of its size. Splitting in halves,
    value(lo..hi) = value(lo..mid) + base(lo..mid) * value(mid..hi), does the
    work as a few large multiplications instead, which Python does much faster.
    """
    if hi - lo <= 64:
        value, base = 0, 1
        for i in range(hi - 1, lo - 1, -1):
            value = value * bases[i] + choices[i]
            base *= bases[i]
        return value, base
    mid = (lo + hi) // 2
    low, low_base = _value(choices, bases, lo, mid)
    high, high_base = _value(choices, bases, mid, hi)
    return low + low_base * high, low_base * high_base


def games_to_bytes(games: Iterable[Game]) -> bytes:
    """Decode games into bytes.

    A game is either a chess.Board (its moves are in move_stack) or a sequence
    of moves. Raises CorruptDataError for an illegal move, a move after the game
    was over, or a game from a custom starting position.
    """
    return bytes_of(value_of(steps_of(games)))
