"""Errors shared by every layer of GambitDrive."""


class CorruptDataError(ValueError):
    """The PGN could not be turned back into the original data.

    Raised for an illegal move, a move after a game was over, a game from a
    custom starting position, or text with no chess moves at all. Every other
    list of games decodes, each to its own message.
    """
