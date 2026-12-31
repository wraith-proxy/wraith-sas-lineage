"""What a column means, from what SAS stores and how it shows it.

The format names are those of #209 and #243, by general knowledge of SAS.
"""

import re

from sas_lineage.models import Kind

# Format name, without width or decimals -> kind. "" is the plain `w.d`.
# A format that is not here says nothing about the meaning.
_FORMATS: dict[str, Kind] = {
    **dict.fromkeys(
        (
            "DATE",
            "YYMMDD",
            "DDMMYY",
            "MMDDYY",
            "MONYY",
            "E8601DA",
            "DOWNAME",
            "YYMMD",
            "YYMMDDN",
        ),
        Kind.DATE,
    ),
    **dict.fromkeys(("DATETIME", "E8601DT", "DTDATE"), Kind.DATETIME),
    **dict.fromkeys(("TIME", "HHMM"), Kind.TIME),
    **dict.fromkeys(("", "COMMA", "DOLLAR", "PERCENT", "Z"), Kind.NUMBER),
}

# A name may hold digits (E8601DA) but cannot end in one: the digits before
# the dot are the width. A `$` format is never matched.
_FORMAT = re.compile(
    r"(?P<name>(?:[A-Z_](?:[A-Z0-9_]*[A-Z_])?)?)(?P<width>\d*)\.\d*"
)


def kind_of(data_type: str, format: str | None) -> Kind | None:
    """What a column means, from its SAS type and format.

    A CHAR column is text. Otherwise the format name decides: a name not in
    _FORMATS says nothing, while the plain w.d format is a number.

    Args:
        data_type: The SAS type of the column, CHAR or NUM.
        format: The SAS format of the column, or None when it has none.

    Returns:
        The kind of the column, or None when neither the type nor the
        format says what the column means.
    """
    if data_type == "CHAR":
        return Kind.TEXT
    said = _FORMAT.fullmatch((format or "").upper())
    if not said or not (said["name"] or said["width"]):
        return None
    return _FORMATS.get(said["name"])
