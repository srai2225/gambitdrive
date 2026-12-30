import os

import chess
import pytest

from gambitdrive import CorruptDataError, codec, decode, encode
from gambitdrive.pgn import read_pgn


@pytest.mark.parametrize("data", [b"A", "नमस्ते ♞".encode(), os.urandom(1500), b"\x00" * 50])
@pytest.mark.parametrize("name", ["", "file.bin"])
def test_round_trip_through_pgn_text(data, name):
    assert decode(encode(data, name=name).pgn) == (data, name)


def test_empty_file_with_a_name_round_trips():
    assert decode(encode(b"", name="empty.txt").pgn) == (b"", "empty.txt")


def test_empty_input_is_refused():
    with pytest.raises(ValueError, match="nothing to encode"):
        encode(b"")


def test_hi_is_four_moves():
    assert encode(b"hi").stats.plies == 4


def test_output_is_moves_only():
    pgn = encode(b"hi").pgn
    assert "[" not in pgn
    assert pgn.startswith("1. ") and pgn.rstrip().endswith("*")


def test_many_tagless_games_decode_in_order():
    data = os.urandom(800)
    pgn = encode(data, max_plies=40).pgn
    assert pgn.count("\n\n") > 2   # several games, separated by blank lines
    assert decode(pgn).data == data


def test_an_ordinary_game_decodes():
    data, _ = decode("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *")
    assert isinstance(data, bytes) and len(data) > 0


def test_a_game_from_a_custom_position_decodes():
    pgn = '[FEN "8/8/8/8/8/8/8/K6k w - - 0 1"]\n[SetUp "1"]\n\n1. Ka2 Kh2 *\n'
    assert isinstance(decode(pgn).data, bytes)


def test_an_edited_game_decodes_to_different_data():
    original = b"transfer 100 rupees"
    first_move = list(read_pgn(encode(original).pgn))[0].move_stack[0]
    edited = chess.Board()
    edited.push(next(m for m in edited.legal_moves if m != first_move))
    payload, _ = codec.games_to_bytes([edited])
    assert payload != original


def test_text_with_no_chess_is_rejected():
    with pytest.raises(CorruptDataError, match="no chess moves"):
        decode("this is not a chess game")


def test_illegal_moves_are_rejected():
    with pytest.raises(CorruptDataError):
        decode("1. e4 e5 2. Ke4 *")
