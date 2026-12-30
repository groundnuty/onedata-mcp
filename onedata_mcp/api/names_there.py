"""The files that a text names and that are not beside it (design/69): a model that reads a list of
files has to compare it with the directory by itself otherwise, before it decides what to change."""

from __future__ import annotations

import re

from onedata_mcp.api import files
from onedata_mcp.utils import OnedataError

MOST_LISTED = 1000  # entries of the directory beside a text
LONGEST = 64 * 1024  # bytes of a text that is read as names
# a name with an extension, alone on its line or after a checksum, as sha256sum writes it
_NAME = re.compile(r"(?:[0-9a-fA-F]{32,128} [ *])?(?:\./)?([^\s/,;:|<>\"'][^/,;:|<>\"']*\.\w{1,8})")


def _names_in(raw: bytes) -> list[str]:
    """The file names of a text that holds one to a line and nothing else, or none."""
    if len(raw) > LONGEST:
        return []
    lines = [x.strip() for x in raw.decode("utf-8", errors="replace").splitlines() if x.strip()]
    found = [m[1] for x in lines if (m := _NAME.fullmatch(x))]
    return list(dict.fromkeys(found)) if len(lines) > 1 and len(found) == len(lines) else []


async def named_and_there(path: str, raw: bytes) -> str | None:
    """Which of the files that a text names are in its directory; None when it is no such list, or
    when that cannot be told."""
    if not path.startswith("/") or not (names := _names_in(raw)):
        return None
    try:
        page = await files.list_children(path.rsplit("/", 1)[0], limit=MOST_LISTED, offset=0)
    except (OnedataError, OSError, ValueError):
        return None
    if page.get("isLast") is not True:
        return None
    there = {str(c.get("name")) for c in page.get("children") or [] if isinstance(c, dict)}
    missing = [n for n in names if n not in there]
    if len(missing) * 2 > len(names):  # names of something else, or of another directory
        return None
    if not missing:
        return f"All {len(names)} files that it names are in its directory."
    said = f"Of the {len(names)} files that it names, {len(names) - len(missing)} are in its "
    are = "is" if len(missing) == 1 else "are"
    shown = ", ".join(missing[:10])
    shown += f" and {len(missing) - 10} more" if len(missing) > 10 else ""
    return (
        f"{said}directory; {shown} {are} not. Another file with a similar name "
        f"is not the one it names: tell the user what is missing."
    )
