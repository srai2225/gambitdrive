import os

from gambitdrive import codec
from gambitdrive.replay import replay


def test_choices_rebuild_the_original_data():
    """The choices the viewer shows, and each game's ending, are what the decoder reads."""
    data = os.urandom(700)
    boards, _ = codec.bytes_to_games(data)
    games = replay(boards)
    assert len(games) > 1

    steps = []
    for number, game in enumerate(games):
        if number:
            steps.append((0, games[number - 1]["end_choices"]))
        steps += [(ply["choice"], ply["choices"]) for ply in game["plies"]]
    assert codec.bytes_of(codec.value_of(steps)) == data


def test_first_moves_count_from_one_and_later_moves_can_end_the_game():
    boards, _ = codec.bytes_to_games(os.urandom(300))
    for game in replay(boards):
        first, *rest = game["plies"]
        assert first["choices"] == 20 and 1 <= first["choice"] <= 20
        assert all(1 <= ply["choice"] < ply["choices"] for ply in rest)


def test_board_after_each_move_matches_the_game():
    boards, _ = codec.bytes_to_games(b"hello")
    game = replay([boards[0]])[0]
    assert game["plies"][-1]["board"] == boards[0].board_fen()
    assert game["result"] == boards[0].result()
