"""SAS text to tokens. The only module that imports `sas-lexer`."""

from dataclasses import dataclass

from sas_lexer import lex_program_from_str
from sas_lexer.token_channel import TokenChannel


@dataclass(frozen=True)
class Tok:
    """One lexed token: its kind, source text, and position.

    Hidden is true for tokens on a channel other than the default, such as
    comments.
    """

    kind: str
    text: str
    start: int
    stop: int
    line: int
    end_line: int
    hidden: bool

    @property
    def is_semicolon(self) -> bool:
        """True when this token is a statement-ending semicolon.

        Returns:
            Whether the token kind is SEMI.
        """
        return self.kind == "SEMI"


def lex(source: str) -> list[Tok]:
    """Lists every token of a SAS program, hidden ones too.

    Never raises: source the lexer cannot read gives an empty list.

    Args:
        source: The SAS program text to tokenise.

    Returns:
        Every token in source order, hidden ones included, or an empty list on
        failure.
    """
    try:
        raw, _errors, _buffer = lex_program_from_str(source)
    except Exception:
        return []
    return [
        Tok(
            kind=t.token_type.name,
            text=source[t.start : t.stop],
            start=t.start,
            stop=t.stop,
            line=t.line,
            end_line=t.end_line,
            hidden=t.channel != TokenChannel.DEFAULT,
        )
        for t in raw
        if t.token_type.name != "EOF"
    ]


UNCLOSED = {
    "UNTERMINATED_COMMENT": "comment",
    "UNTERMINATED_STRING_LITERAL": "quote",
}


def unclosed(source: str) -> tuple[str, int] | None:
    """Finds a comment or quote the source leaves open.

    Never raises: source the lexer cannot read gives None.

    Args:
        source: The SAS program text to check.

    Returns:
        A pair of the kind, comment or quote, and the line where it opens, or
        None when every comment and quote closes.
    """
    try:
        raw, errors, _buffer = lex_program_from_str(source)
    except Exception:
        return None
    for error in errors:
        kind = UNCLOSED.get(error.error_kind.name)
        index = error.last_token_index
        if kind and index is not None and 0 <= index < len(raw):
            return kind, raw[index].line
    return None
