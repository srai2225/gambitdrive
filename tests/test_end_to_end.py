import os
import random
import re

import chess
import chess.pgn
import pytest

from gambitdrive import CorruptDataError, decode, encode


@pytest.mark.parametrize("data", [b"A", "नमस्ते ♞".encode(), os.urandom(1500), b"\x00" * 50])
def test_round_trip_through_pgn_text(data):
    assert decode(encode(data).pgn) == data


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
    pgn = encode(data).pgn
    assert pgn.count("\n\n") > 2   # several games, separated by blank lines
    assert decode(pgn) == data


def test_an_ordinary_game_decodes():
    data = decode("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *")
    assert isinstance(data, bytes) and len(data) > 0


def test_a_decoded_game_encodes_back_to_the_same_moves():
    game = "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *"
    assert encode(decode(game)).pgn.strip() == game


def test_where_games_split_changes_the_message():
    assert decode("1. b3 Nh6 *") != decode("1. b3 *\n\n1. g4 *")


def test_a_game_from_a_custom_position_is_refused():
    pgn = '[FEN "8/8/8/8/8/8/8/K6k w - - 0 1"]\n[SetUp "1"]\n\n1. Ka2 Kh2 *\n'
    with pytest.raises(CorruptDataError, match="custom position"):
        decode(pgn)


def test_an_edited_game_decodes_to_different_data():
    original = b"transfer 100 rupees"
    pgn = encode(original).pgn
    edited = pgn.replace("1. ", "1. e4 *\n\n1. ", 1)   # an extra one move game in front
    assert decode(edited) != original


def test_text_with_no_chess_is_rejected():
    with pytest.raises(CorruptDataError, match="no chess moves"):
        decode("this is not a chess game")


def test_illegal_moves_are_rejected():
    with pytest.raises(CorruptDataError):
        decode("1. e4 e5 2. Ke4 *")


OPERA_GAME = (
    "1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7 "
    "8. Nc3 c6 9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 "
    "14. Rd1 Qe6 15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0"
)


def test_a_game_exported_from_a_chess_website_decodes():
    """Tag lines, clock comments and "1..." markers, as chess.com exports a game."""
    moves = re.sub(r"(\d+)\. (\S+) (\S+)",
                   r"\1. \2 {[%clk 0:09:58]} \1... \3 {[%clk 0:09:57]}", OPERA_GAME)
    exported = ('[Event "Live Chess"]\n[Site "Chess.com"]\n[Round "-"]\n[Result "1-0"]\n'
                '[Link "https://www.chess.com/game/live/1"]\n\n' + moves + "\n")
    assert decode(exported) == decode(OPERA_GAME)


def test_piece_symbols_and_typographic_dashes_read_as_plain_pgn():
    fancy = (OPERA_GAME.replace("Nf3", "♘f3").replace("Qxf3", "♕×f3")
             .replace("O-O-O", "O–O–O").replace("1-0", "1–0"))
    assert decode(fancy) == decode(OPERA_GAME)


def test_real_games_each_decode_to_their_own_message():
    rng = random.Random(7)
    seen = {}
    for _ in range(300):
        board = chess.Board()
        for _ in range(rng.randrange(1, 60)):
            if board.is_game_over():
                break
            board.push(rng.choice(list(board.legal_moves)))
        pgn = chess.pgn.Game.from_board(board).accept(chess.pgn.StringExporter(headers=False))
        moves = " ".join(m.uci() for m in board.move_stack)
        seen.setdefault(decode(pgn), set()).add(moves)
    assert all(len(games) == 1 for games in seen.values())
