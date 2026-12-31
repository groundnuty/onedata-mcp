"""What several answers of one round have in common (M-239, M-243, M-244).

A model that asks about twenty files in one round has only the order of the answers to tell them
apart by. So an answer about one file begins with `file`: the path where it is known without another
request, else what the caller gave. An error about one file begins with what the caller gave: a
refusal passed on from Onedata names a long id and no path, and models laid it to the file
beside."""

from __future__ import annotations

import re
from typing import Any

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext

from onedata_mcp.api.files import MiscopiedFileId

# The inputs that name the one file, or directory, that a call is about. A tool with two
# (copy_file, move_file) is left as it is, and a search's `path` is where it looks.
_ONE_FILE = ("file_id_or_path", "path", "parent_id_or_path")
_SEARCHES = ("query_by_metadata",)


def about_file(file: str, answer: Any) -> Any:
    """`answer` with `file` first. What is no object is left as it is."""
    return {"file": file, **answer} if isinstance(answer, dict) else answer


def _names_the_file_meant(error: BaseException) -> bool:
    """A write refused for a miscopied id names the file it can only be, by its path."""
    return isinstance(getattr(error.__cause__, "__cause__", None), MiscopiedFileId)


def _names_it(text: str, given: str) -> bool:
    """Whether `text` names `given` itself: as a whole, and not only in the address of a request to
    Onedata, where nobody looks for it."""
    rest = text.replace(f"/data/{given}", "")
    return bool(re.search(rf"(?<![\w-]){re.escape(given)}(?![\w/-]|\.\w)", rest))


class FileNamedInErrors(Middleware):
    """Puts the file of the call before the text of an error that does not name it."""

    async def on_call_tool(self, context: MiddlewareContext[Any], call_next: CallNext) -> Any:
        try:
            return await call_next(context)
        except ToolError as error:
            name, arguments = context.message.name, context.message.arguments or {}
            given = next((v for k in _ONE_FILE if isinstance(v := arguments.get(k), str) and v), "")
            text = str(error)
            if name in _SEARCHES or not given or _names_it(text, given):
                raise
            if _names_the_file_meant(error):
                raise
            # FastMCP's own words stay first: clients and logs know an error by them
            own = f"Error calling tool {name!r}: "
            head, rest = (own, text[len(own) :]) if text.startswith(own) else ("", text)
            shown = "".join(c for c in given if c.isprintable())
            raise ToolError(f"{head}{shown}: {rest}") from error
