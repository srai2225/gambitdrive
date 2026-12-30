"""GambitDrive: store any file as a sequence of legal chess games, one to one."""

from .core import decode, encode
from .errors import CorruptDataError
from .filetype import FileType, detect

__all__ = ["encode", "decode", "detect", "FileType", "CorruptDataError"]
__version__ = "0.2.0"
