import os

from gambitdrive import codec, container
from gambitdrive.codec import BLOCK_CAPACITY
from gambitdrive.replay import replay


def test_digits_rebuild_the_original_payload():
    """The digits the viewer shows are exactly the ones the decoder uses."""
    payload, flags = container.pack(os.urandom(700), "x.bin")
    boards, _ = codec.bytes_to_games(payload, flags, max_plies=60)
    games = replay(boards)

    rebuilt, block, capacity = b"", [], 1
    for game in games:
        for ply in game["plies"]:
            block.append((ply["digit"], ply["base"]))
            capacity *= ply["base"]
            if capacity >= BLOCK_CAPACITY:
                rebuilt += codec.digits_to_block(block)
                block, capacity = [], 1
    final, final_flags = codec.digits_to_final(block)
    assert (rebuilt + final, final_flags) == (payload, flags)


def test_board_after_each_move_matches_the_game():
    payload, flags = container.pack(b"hello")
    boards, _ = codec.bytes_to_games(payload, flags)
    game = replay([boards[0]])[0]
    assert game["plies"][-1]["board"] == boards[0].board_fen()
    assert game["result"] == boards[0].result()
