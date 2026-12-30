"""GambitDrive: store any file as a sequence of legal chess games."""

from .core import decode, encode
from .errors import CorruptDataError

__all__ = ["encode", "decode", "CorruptDataError"]
__version__ = "0.1.0"
