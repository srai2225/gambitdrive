"""Recognises a decoded file's type from its first bytes.

The games keep a file's contents but not its name: a stored name would be a
second way to read the same moves (see core.py). So the type is recognised from
the file itself, the way most programs do, to give a download a sensible name
such as decoded.png.

Only signatures of 3 bytes or more are used. A game played online decodes to
random bytes, which would match a 2-byte signature (such as "BM" for BMP) about
once in 65,536 games and be called a picture.
"""

from __future__ import annotations

import io
import zipfile
from typing import NamedTuple


class FileType(NamedTuple):
    extension: str   # "png", "txt"; "bin" when unknown
    label: str       # "PNG image", "Text"; "" when unknown

    @property
    def known(self) -> bool:
        return bool(self.label)


TEXT = FileType("txt", "Text")
UNKNOWN = FileType("bin", "")

_SIGNATURES = [
    (b"\x89PNG\r\n\x1a\n", FileType("png", "PNG image")),
    (b"\xff\xd8\xff", FileType("jpg", "JPEG image")),
    (b"GIF87a", FileType("gif", "GIF image")),
    (b"GIF89a", FileType("gif", "GIF image")),
    (b"%PDF-", FileType("pdf", "PDF document")),
    (b"PK\x03\x04", FileType("zip", "ZIP archive")),
    (b"PK\x05\x06", FileType("zip", "ZIP archive")),   # an empty one
    (b"\x1f\x8b\x08", FileType("gz", "gzip archive")),
    (b"7z\xbc\xaf\x27\x1c", FileType("7z", "7-Zip archive")),
    (b"Rar!\x1a\x07", FileType("rar", "RAR archive")),
    (b"ID3", FileType("mp3", "MP3 audio")),
    (b"OggS", FileType("ogg", "Ogg audio")),
    (b"fLaC", FileType("flac", "FLAC audio")),
    (b"wOFF", FileType("woff", "WOFF font")),
    (b"wOF2", FileType("woff2", "WOFF2 font")),
    (b"SQLite format 3\x00", FileType("sqlite", "SQLite database")),
]

_RIFF = {   # bytes 8 to 12 of a RIFF file
    b"WEBP": FileType("webp", "WebP image"),
    b"WAVE": FileType("wav", "WAV audio"),
    b"AVI ": FileType("avi", "AVI video"),
}

_FTYP = {   # bytes 8 to 12 of an ISO media file, after "ftyp"
    b"qt  ": FileType("mov", "QuickTime video"),
    b"M4A ": FileType("m4a", "M4A audio"),
    b"heic": FileType("heic", "HEIC image"),
    b"heix": FileType("heic", "HEIC image"),
    b"mif1": FileType("heic", "HEIC image"),
    b"avif": FileType("avif", "AVIF image"),
}

# Word, Excel, PowerPoint and EPUB files are ZIP archives; their contents tell them apart.
_ZIP_KINDS = [
    ("word/", FileType("docx", "Word document")),
    ("xl/", FileType("xlsx", "Excel spreadsheet")),
    ("ppt/", FileType("pptx", "PowerPoint presentation")),
]


def _zip_kind(data: bytes) -> FileType:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            if "mimetype" in names and archive.read("mimetype") == b"application/epub+zip":
                return FileType("epub", "EPUB book")
    except Exception:   # damaged or not really a ZIP: still call it one
        return FileType("zip", "ZIP archive")
    for prefix, kind in _ZIP_KINDS:
        if any(name.startswith(prefix) for name in names):
            return kind
    return FileType("zip", "ZIP archive")


def _text_kind(data: bytes) -> FileType:
    head = data[:1024].lstrip().lower()
    if head.startswith(b"<svg") or head.startswith(b"<?xml") and b"<svg" in head:
        return FileType("svg", "SVG image")
    if head.startswith(b"<!doctype html") or head.startswith(b"<html"):
        return FileType("html", "HTML page")
    return TEXT


def detect(data: bytes) -> FileType:
    """The type of a decoded file, or UNKNOWN."""
    for signature, kind in _SIGNATURES:
        if data.startswith(signature):
            return _zip_kind(data) if kind.extension == "zip" else kind
    if data[:4] == b"RIFF" and data[8:12] in _RIFF:
        return _RIFF[data[8:12]]
    if data[4:8] == b"ftyp":
        return _FTYP.get(data[8:12], FileType("mp4", "MP4 video"))
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return UNKNOWN
    return _text_kind(data) if data else UNKNOWN
