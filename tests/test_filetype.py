import io
import os
import zipfile

import pytest

from gambitdrive import decode, detect
from gambitdrive.filetype import TEXT, UNKNOWN


def zip_with(*names, mimetype=None):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        if mimetype:
            archive.writestr("mimetype", mimetype)
        for name in names:
            archive.writestr(name, "x")
    return buffer.getvalue()


@pytest.mark.parametrize("data, extension", [
    (b"\x89PNG\r\n\x1a\n" + os.urandom(20), "png"),
    (b"\xff\xd8\xff\xe0" + os.urandom(20), "jpg"),
    (b"GIF89a" + os.urandom(20), "gif"),
    (b"%PDF-1.7\n", "pdf"),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "webp"),
    (b"\x00\x00\x00\x20ftypisom", "mp4"),
    (b"\x00\x00\x00\x20ftypqt  ", "mov"),
    (zip_with("a.txt"), "zip"),
    (zip_with("word/document.xml"), "docx"),
    (zip_with("xl/workbook.xml"), "xlsx"),
    (zip_with("ppt/presentation.xml"), "pptx"),
    (zip_with("OEBPS/a.html", mimetype="application/epub+zip"), "epub"),
    (b"PK\x03\x04 but damaged", "zip"),
    (b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "svg"),
    (b"<!DOCTYPE html><html></html>", "html"),
])
def test_common_file_types_are_recognised(data, extension):
    assert detect(data).extension == extension and detect(data).known


def test_text_and_unknown_bytes():
    assert detect("नमस्ते".encode()) == TEXT
    assert detect(b"\xff\xfe\x00\x81") == UNKNOWN
    assert detect(b"") == UNKNOWN


def test_real_games_are_rarely_mistaken_for_files():
    # Two-byte signatures are left out, so random bytes almost never match one.
    games = ["1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *", "1. d4 d5 2. c4 e6 3. Nc3 Nf6 *",
             "1. c4 e5 2. Nc3 Nf6 3. g3 d5 4. cxd5 Nxd5 *"]
    assert not any(detect(decode(game)).known and detect(decode(game)) != TEXT for game in games)
