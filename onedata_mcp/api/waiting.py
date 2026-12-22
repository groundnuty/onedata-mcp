"""The bounded wait shared by a copy's report (M-63) and a new rule's status (M-99)."""

from __future__ import annotations

import logging
import math
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any


def wait_from_env(env: str, default: float, cap: float, logger: logging.Logger) -> float:
    """How long a wait may take, in seconds: the env value, else `default`; never above `cap`.
    0 is allowed: one read, no waiting."""
    raw = os.environ.get(env, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not value >= 0:  # a negative value, or not a number
        logger.warning("%s is not a number of seconds from 0 up; using %s s", env, default)
        return default
    if value > cap:
        logger.warning("%s above %s s is cut to %s s", env, cap, cap)
    return min(value, cap)


async def reads_until(
    read: Callable[[], Awaitable[Any]],
    *,
    start: float,
    wait: float,
    every: float,
    timeout: float,
    clock: Callable[[], float],
    sleep: Callable[[float], Awaitable[Any]],
    wait_for: Callable[..., Awaitable[Any]],
) -> AsyncIterator[tuple[Any, float]]:
    """Call `read` at once, then every `every` seconds until `start + wait`; yield what each call
    returned (None when it failed) and when, in seconds after `start`. The caller leaves the loop
    to stop early.

    Each read is cut off after `timeout`, and every read after the first also at the wait's end;
    one cut only by the wait's end yields nothing. No read starts once the wait is over, and no
    sleep is taken that no read could follow. `clock`, `sleep` and `wait_for` are the caller's,
    so a test can run the wait on a fake clock."""
    deadline = start + wait
    first = True
    while True:
        remaining = deadline - clock()
        if not first and remaining <= 0:
            return
        limit = timeout if first else min(timeout, remaining)
        first = False
        try:
            result = await wait_for(read(), limit)
        except TimeoutError:
            if limit < timeout:  # the wait ended during this read: not a failed read
                return
            result = None
        except Exception:  # noqa: BLE001 - best effort: a failed read is skipped
            result = None
        yield result, round(clock() - start, 1)
        if deadline - clock() <= every:  # no read could follow the sleep
            return
        await sleep(every)
