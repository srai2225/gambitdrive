"""Errors shared by every layer of GambitDrive."""


class CorruptDataError(ValueError):
    """The PGN could not be turned back into the original data.

    Raised for anything from an illegal move to a failed checksum. Any legal
    chess game decodes to *some* number, so without these checks a random PGN
    would silently "decode" into garbage.
    """
