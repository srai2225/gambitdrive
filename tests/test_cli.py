import os

from gambitdrive.cli import main


def test_encode_and_decode_a_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    original = os.urandom(300)
    (tmp_path / "secret.bin").write_bytes(original)

    assert main(["encode", "secret.bin", "-o", "secret.pgn"]) == 0
    assert main(["decode", "secret.pgn", "-o", "restored.bin"]) == 0
    assert (tmp_path / "restored.bin").read_bytes() == original


def test_decode_will_not_overwrite_without_force(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "notes.txt").write_text("remember the milk")
    assert main(["encode", "notes.txt", "-o", "notes.pgn"]) == 0

    assert main(["decode", "notes.pgn", "-o", "out.txt"]) == 0
    assert (tmp_path / "out.txt").read_text() == "remember the milk"
    assert main(["decode", "notes.pgn", "-o", "out.txt"]) == 1
    assert main(["decode", "notes.pgn", "-o", "out.txt", "--force"]) == 0


def test_text_mode_prints_to_stdout(tmp_path, monkeypatch, capsysbinary):
    monkeypatch.chdir(tmp_path)
    assert main(["encode", "--text", "hello chess", "-o", "msg.pgn"]) == 0
    capsysbinary.readouterr()
    assert main(["decode", "msg.pgn"]) == 0
    assert capsysbinary.readouterr().out == b"hello chess"


def test_a_file_is_not_dumped_into_a_terminal(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n" + os.urandom(40))
    assert main(["encode", "pic.png", "-o", "pic.pgn"]) == 0
    capsys.readouterr()
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    assert main(["decode", "pic.pgn"]) == 1
    err = capsys.readouterr().err
    assert "PNG image" in err and "-o decoded.png" in err


def test_an_ordinary_game_decodes(tmp_path, monkeypatch, capsysbinary):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "game.pgn").write_text("1. e4 e5 2. Nf3 Nc6 *\n")
    assert main(["decode", "game.pgn"]) == 0
    assert len(capsysbinary.readouterr().out) > 0


def test_illegal_moves_give_a_clear_error(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "bad.pgn").write_text("1. e4 e5 2. Ke4 *\n")
    assert main(["decode", "bad.pgn"]) == 2
    assert "error:" in capsys.readouterr().err
