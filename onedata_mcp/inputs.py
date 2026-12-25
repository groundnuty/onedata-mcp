"""Inputs that are not as published but mean something clear (design/43).

- A page token given as the text `null`, `None` or nothing is no token (M-134).
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import BeforeValidator


def _no_token(value: Any) -> Any:
    """A real token is an opaque text, 16 characters or more in every stored answer."""
    return (
        None if isinstance(value, str) and value.strip().lower() in ("", "null", "none") else value
    )


# A listing's page token. The validator adds nothing to the published schema.
PageToken = Annotated[str | None, BeforeValidator(_no_token)]
