import random

import chess
import pytest

from gambitdrive import codec
from gambitdrive.codec import bytes_of, bytes_to_games, games_to_bytes, number_of
from gambitdrive.errors import CorruptDataError


def random_bytes(rng, size):
    return bytes(rng.randrange(256) for _ in range(size))


def random_game(rng, plies):
    board = chess.Board()
    for _ in range(plies):
        moves = codec.playable_moves(board)
        if not moves:
            break
        board.push(rng.choice(moves))
    return board


def moves_of(games):
    """Games as plain move lists, to compare them."""
    return [[m.uci() for m in (g.move_stack if isinstance(g, chess.Board) else g)] for g in games]


def from_san(*games):
    out = []
    for text in games:
        board = chess.Board()
        for san in text.split():
            board.push_san(san)
        out.append(board)
    return out


@pytest.mark.parametrize("size", [1, 2, 3, 16, 255, 256, 257, 777, 3000])
def test_round_trip(size):
    data = random_bytes(random.Random(size), size)
    boards, _ = bytes_to_games(data)
    assert games_to_bytes(boards) == data


@pytest.mark.parametrize("data", [b"\x00", b"\x00\x00\x00", b"\xff" * 40, b"\x00hi"])
def test_leading_zeros_and_edge_bytes_survive(data):
    assert games_to_bytes(bytes_to_games(data)[0]) == data


def test_hi_takes_the_minimum_four_moves():
    # 2 bytes have 65,536 values; 3 moves make at most about 20 * 20 * 30 = 12,000 games.
    _, stats = bytes_to_games(b"hi")
    assert stats.plies == 4


def test_nothing_to_store_means_no_moves():
    boards, stats = bytes_to_games(b"")
    assert boards == [] and stats.plies == 0
    assert games_to_bytes([]) == b""


def test_bijective_numbering():
    assert [bytes_of(n) for n in range(4)] == [b"", b"\x00", b"\x01", b"\x02"]
    assert bytes_of(256) == b"\xff" and bytes_of(257) == b"\x00\x00"
    for n in range(70_000):
        assert number_of(bytes_of(n)) == n
    rng = random.Random(0)
    for data in [b"\x00" * 1000, b"\xff" * 1000, b"hi"] + [random_bytes(rng, k) for k in range(300)]:
        assert bytes_of(number_of(data)) == data


def test_every_number_has_its_own_games():
    """Numbers 1 to 5,000: all different games, each decoding back to its number."""
    seen = set()
    for n in range(1, 5001):
        games, _ = bytes_to_games(bytes_of(n))
        key = repr(moves_of(games))
        assert key not in seen
        seen.add(key)
        assert number_of(games_to_bytes(games)) == n


def test_every_short_list_of_games_has_its_own_number():
    """All 820 lists of games with at most 2 moves in total, the split included."""
    first_moves = codec.candidate_moves(chess.Board())
    lists = [[[m]] for m in first_moves]
    for m in first_moves:
        board = chess.Board()
        board.push(m)
        lists += [[[m, reply]] for reply in board.legal_moves]   # one game of 2 moves
        lists += [[[m], [m2]] for m2 in first_moves]             # two games of 1 move
    assert len(lists) == 820

    numbers = set()
    for games in lists:
        n = number_of(games_to_bytes(games))
        assert n not in numbers
        numbers.add(n)
        assert moves_of(bytes_to_games(bytes_of(n))[0]) == moves_of(games)


@pytest.mark.parametrize("seed", range(30))
def test_encoding_what_a_game_decodes_to_gives_back_that_game(seed):
    rng = random.Random(seed)
    games = [random_game(rng, rng.randrange(1, 150)) for _ in range(rng.randrange(1, 4))]
    assert moves_of(bytes_to_games(games_to_bytes(games))[0]) == moves_of(games)


def test_games_that_used_to_share_a_message_now_differ():
    variants = [
        from_san("b3 Nh6 g3 f5"),
        from_san("b4 Nh6 g3 f5"),          # once a flag bit, which was ignored
        from_san("b3 Nh6 g3 f5 a3"),       # once a move worth zero at the end
        from_san("b3 Nh6"),
        from_san("b3", "g4"),              # once the same digits split differently
    ]
    assert len({games_to_bytes(games) for games in variants}) == len(variants)


def test_a_game_after_checkmate_round_trips():
    games = from_san("f3 e5 g4 Qh4#", "e4")
    assert moves_of(bytes_to_games(games_to_bytes(games))[0]) == moves_of(games)


def test_encoded_games_are_legal_and_never_empty():
    boards, stats = bytes_to_games(random_bytes(random.Random(7), 2000))
    assert stats.games == len(boards) > 1
    assert all(board.move_stack for board in boards)
    assert stats.plies == sum(len(board.move_stack) for board in boards)


def test_mixed_radix_beats_power_of_two():
    _, stats = bytes_to_games(random_bytes(random.Random(5), 400))
    assert stats.bits_stored > stats.bits_power_of_two
    assert stats.gain_over_power_of_two > 0


@pytest.mark.parametrize("seed", range(20))
def test_any_legal_game_decodes(seed):
    rng = random.Random(seed)
    games = [random_game(rng, rng.randrange(1, 300)) for _ in range(rng.randrange(1, 4))]
    assert isinstance(games_to_bytes(games), bytes)


def test_moves_after_the_game_is_over_are_refused():
    # The starting position comes back for the fifth time: fivefold repetition ends the game.
    shuffle = "Nf3 Nf6 Ng1 Ng8 " * 4
    assert games_to_bytes(from_san(shuffle))
    with pytest.raises(CorruptDataError, match="fivefold repetition"):
        games_to_bytes(from_san(shuffle + "e4"))


def test_game_from_a_custom_position_is_refused():
    board = chess.Board("8/8/4k3/8/3QK3/8/8/8 w - - 0 1")
    board.push_san("Qd5+")
    with pytest.raises(CorruptDataError, match="custom position"):
        games_to_bytes([board])


def test_illegal_move_is_rejected():
    with pytest.raises(CorruptDataError, match="not a legal move"):
        games_to_bytes([[chess.Move.from_uci("e2e5")]])
