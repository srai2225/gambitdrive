import os

from gambitdrive.cli import _safe_name, main


def test_encode_and_decode_a_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    original = os.urandom(300)
    (tmp_path / "secret.bin").write_bytes(original)

    assert main(["encode", "secret.bin", "-o", "secret.pgn"]) == 0
    assert main(["decode", "secret.pgn", "-o", "restored.bin"]) == 0
    assert (tmp_path / "restored.bin").read_bytes() == original


def test_decode_restores_the_stored_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "notes.txt").write_text("remember the milk")
    assert main(["encode", "in/notes.txt", "-o", "notes.pgn"]) == 0

    assert main(["decode", "notes.pgn"]) == 0
    assert (tmp_path / "notes.txt").read_text() == "remember the milk"
    # A second decode must not overwrite it without --force.
    assert main(["decode", "notes.pgn"]) == 1
    assert main(["decode", "notes.pgn", "--force"]) == 0


def test_text_mode_prints_to_stdout(tmp_path, monkeypatch, capsysbinary):
    monkeypatch.chdir(tmp_path)
    assert main(["encode", "--text", "hello chess", "-o", "msg.pgn"]) == 0
    capsysbinary.readouterr()
    assert main(["decode", "msg.pgn"]) == 0
    assert capsysbinary.readouterr().out == b"hello chess"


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


def test_no_name_flag(tmp_path, monkeypatch, capsysbinary):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "notes.txt").write_bytes(b"hi")
    assert main(["encode", "notes.txt", "--no-name", "-o", "n.pgn"]) == 0
    capsysbinary.readouterr()
    assert main(["decode", "n.pgn"]) == 0
    assert capsysbinary.readouterr().out == b"hi"


def test_stored_name_cannot_escape_the_folder():
    assert _safe_name("../../.bashrc") == ".bashrc"
    assert _safe_name("/etc/passwd") == "passwd"
    assert _safe_name("..\\..\\evil.exe") == "evil.exe"
    assert _safe_name("..") == ""
    assert _safe_name("") == ""
