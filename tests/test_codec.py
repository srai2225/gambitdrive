import random

import chess
import pytest

from gambitdrive import codec
from gambitdrive.codec import BLOCK_BYTES, bytes_of, number_of
from gambitdrive.errors import CorruptDataError


def random_bytes(rng, size):
    return bytes(rng.randrange(256) for _ in range(size))


def random_game(rng, plies, start=None):
    board = chess.Board(start) if start else chess.Board()
    for _ in range(plies):
        moves = list(board.legal_moves)
        if not moves:
            break
        board.push(rng.choice(moves))
    return board


@pytest.mark.parametrize("size", [0, 1, 2, 3, 16, 255, 256, 257, 511, 512, 777, 3 * BLOCK_BYTES])
@pytest.mark.parametrize("flags", [0, 3])
def test_round_trip(size, flags):
    payload = random_bytes(random.Random(size), size)
    boards, _ = codec.bytes_to_games(payload, flags)
    assert codec.games_to_bytes(boards) == (payload, flags)


def test_hi_takes_the_minimum_four_moves():
    # 2 bytes have 65,536 values; 3 moves make at most about 20 * 20 * 30 = 12,000 games.
    _, stats = codec.bytes_to_games(b"hi")
    assert stats.plies == 4


def test_nothing_to_store_means_no_moves():
    boards, stats = codec.bytes_to_games(b"", 0)
    assert boards == [] and stats.plies == 0
    assert codec.games_to_bytes([]) == (b"", 0)


def test_bijective_numbering():
    assert [bytes_of(n) for n in range(4)] == [b"", b"\x00", b"\x01", b"\x02"]
    assert bytes_of(256) == b"\xff" and bytes_of(257) == b"\x00\x00"
    for n in range(70_000):
        assert number_of(bytes_of(n)) == n
    for data in [b"\x00\x00\x00", b"\xff" * 40, b"hi"]:
        assert bytes_of(number_of(data)) == data


def test_largest_final_segment_does_not_close_a_block():
    payload = b"\xff" * (BLOCK_BYTES - 1)
    boards, _ = codec.bytes_to_games(payload, 3)
    assert codec.games_to_bytes(boards) == (payload, 3)


def test_every_game_is_legal_and_ends_for_a_reason():
    boards, stats = codec.bytes_to_games(random_bytes(random.Random(7), 600), max_plies=50)
    assert stats.games == len(boards) > 1
    for board in boards[:-1]:
        assert board.is_game_over() or board.ply() == 50


def test_games_that_end_naturally_are_handled():
    payload = random_bytes(random.Random(42), 3000)
    boards, _ = codec.bytes_to_games(payload, max_plies=100_000)
    assert len(boards) > 1
    assert all(board.is_game_over() for board in boards[:-1])
    assert codec.games_to_bytes(boards) == (payload, 0)


def test_decoding_ignores_where_games_were_split():
    payload = random_bytes(random.Random(3), 600)
    short, _ = codec.bytes_to_games(payload, max_plies=10)
    long, _ = codec.bytes_to_games(payload, max_plies=500)
    assert len(short) > len(long)
    assert codec.games_to_bytes(short) == codec.games_to_bytes(long) == (payload, 0)


def test_mixed_radix_beats_power_of_two():
    _, stats = codec.bytes_to_games(random_bytes(random.Random(5), 400))
    assert stats.bits_stored > stats.bits_power_of_two
    assert stats.gain_over_power_of_two > 0


@pytest.mark.parametrize("seed", range(20))
def test_any_legal_game_decodes(seed):
    rng = random.Random(seed)
    games = [random_game(rng, rng.randrange(1, 300)) for _ in range(rng.randrange(1, 4))]
    payload, flags = codec.games_to_bytes(games)
    assert isinstance(payload, bytes) and 0 <= flags <= 3


def test_game_from_a_custom_position_decodes():
    board = random_game(random.Random(1), 30, start="8/8/4k3/8/3QK3/8/8/8 w - - 0 1")
    payload, _ = codec.games_to_bytes([board])
    assert isinstance(payload, bytes)


def test_illegal_move_is_rejected():
    with pytest.raises(CorruptDataError, match="not a legal move"):
        codec.games_to_bytes([[chess.Move.from_uci("e2e5")]])
