"""Games written in common styles other than standard PGN read the same way."""

import chess
import pytest

from gambitdrive import decode
from gambitdrive.pgn import read_pgn, standardize

# Castling both ways, captures, en passant (8...exd3), a promotion (10. bxa8=Q) and check.
STANDARD = (
    "1. e4 d5 2. exd5 c6 3. dxc6 Nf6 4. cxb7 e5 5. Nf3 Bd6 6. Bc4 O-O 7. O-O e4 "
    "8. d4 exd3 9. Qxd3 Qe7 10. bxa8=Q Bc5 11. Qxb8 Ba6 12. Nc3 Bxc4 13. Qxc4 Qe6 "
    "14. Re1 Ng4 15. Qxf8+ Kxf8 16. Qxe6 *"
)


def styled(*pairs):
    text = STANDARD
    for old, new in pairs:
        assert old in text
        text = text.replace(old, new)
    return text


@pytest.mark.parametrize("text", [
    styled(("Nf3", "♘f3"), ("Qxd3", "♕xd3")),           # piece symbols
    styled(("Qxd3", "Q×d3"), ("1. e4", "1.  e4")),            # "×" for a capture
    styled(("1. e4", "1. e2-e4"), ("Nf3", "Ng1-f3")),              # long algebraic
    styled(("1. e4", "1. e2e4"), ("5. Nf3", "5. g1f3")),           # computer notation
    styled(("O-O", "0-0")),                                        # castling with zeros
    styled(("O-O", "o-o")),                                        # lowercase castling
    styled(("O-O", "O–O")),                                   # typographic dash
    styled(("Nf3", "nf3"), ("Qxd3", "qxd3"), ("Re1", "re1")),      # lowercase pieces
    styled(("Bc4", "bc4")),                                        # lowercase bishop
    styled(("bxa8=Q", "bxa8Q")),                                   # promotion without "="
    styled(("bxa8=Q", "bxa8(Q)")),                                 # promotion in brackets
    styled(("bxa8=Q", "bxa8/q")),                                  # promotion with a slash
    styled(("exd5", "e:d5")),                                      # capture with a colon
    styled(("exd3", "exd3 e.p.")),                                 # en passant mark
    styled(("Qxf8+", "Qxf8++")),                                   # old double check mark
    styled(("1. e4", "1. e4!?"), ("Nf6", "Nf6!!")),                # annotations
    styled(("5. Nf3", "5.nf3")),                                   # no space after the number
])
def test_common_styles_decode_like_standard_pgn(text):
    assert decode(text) == decode(STANDARD)


def test_tag_lines_and_comments_are_left_alone():
    text = '[White "o-o nf3 e8(Q)"]\n\n1. e4 {try nf3, o-o or e8(Q)} e5 ; nf3 later\n2. nf3 *'
    out = standardize(text)
    assert '[White "o-o nf3 e8(Q)"]' in out
    assert "{try nf3, o-o or e8(Q)}" in out
    assert "; nf3 later" in out
    assert "2. Nf3 *" in out


# A black knight on c3 can be taken by the b2 pawn or by the e1 bishop.
CHOICE = '[FEN "4k3/8/8/8/8/2n5/1P6/4BK2 w - - 0 1"]\n[SetUp "1"]\n\n1. {} *'


def test_lowercase_b_keeps_its_standard_meaning_when_legal():
    board = next(read_pgn(CHOICE.replace("{}", "bxc3")))
    assert board.move_stack == [chess.Move.from_uci("b2c3")]   # the pawn, as standard


def test_lowercase_b_reads_as_a_bishop_when_a_pawn_cannot_move_there():
    board = next(read_pgn(CHOICE.replace("{}", "bd2")))
    assert board.move_stack == [chess.Move.from_uci("e1d2")]
