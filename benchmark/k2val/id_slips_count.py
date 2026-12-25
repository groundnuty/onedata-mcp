"""How many miscopied file ids of stored trials their own checksum puts right (M-143, design/45).

    make k2val-id-slips ROOT=<artefact root>

Offline, reads only. Every id-shaped value that a tool was given and that no file id can be is
compared with the whole ids that the trial had shown before that call: the server's search
(`copied_ids.whole_file_ids_near`) should leave the one it was copied from, or nothing."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from onedata_mcp.api.files import _file_id_parts, _starts_as_file_id
from onedata_mcp.copied_ids import whole_file_ids_near

_LONG_HEX = re.compile(r"[0-9A-Fa-f]{100,}")


def miscopies(row: dict[str, Any]) -> Iterator[tuple[str, set[str]]]:
    """Each miscopied value of one stored trial, once, with the whole ids shown before it."""
    shown, seen = [row.get("brief") or ""], set()
    for call in row.get("tool_calls") or ():
        for value in (call.get("arguments") or {}).values():
            if not isinstance(value, str) or value.startswith("/") or value in seen:
                continue
            if _starts_as_file_id(value) and _file_id_parts(value) is None:
                seen.add(value)
                found = {one.upper() for text in shown for one in _LONG_HEX.findall(text)}
                yield value, {one for one in found if _file_id_parts(one)}
        shown.append(json.dumps(call.get("result")))


def verdict(value: str, whole: set[str]) -> str:
    near = whole_file_ids_near(value)
    if not near:
        return "no id one slip away"
    if len(near) > 1:
        return "several ids" + (", the right one among them" if whole & set(near) else "")
    return "one id, the right one" if near[0] in whole else "one id, a wrong one"


def main(root: str) -> None:
    counts: Counter[str] = Counter()
    for path in sorted(Path(root).glob("**/*__*.jsonl")):
        for line in path.open():
            if "0000000000" not in line:
                continue
            for value, whole in miscopies(json.loads(line)):
                found = verdict(value, whole)
                counts[found] += 1
                if found not in ("one id, the right one", "no id one slip away"):
                    print(f"{found}: {path.name} {value[:24]}...")
    print(sum(counts.values()), "miscopied values:", dict(counts.most_common()))


if __name__ == "__main__":
    main(sys.argv[1])
