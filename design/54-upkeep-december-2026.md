# Upkeep of December 2026

Status: section 1, the libraries (M-161), built 2026-12-26 on `chore/libraries`, agreed by the operator. Unit tests, the MCP conformance suite, and the server served over stdio and HTTP; no live run. No trial is owed: definitions and answers are what they were.

# 1. Libraries (M-161)

## What moved, and why

`uv.lock` moves only where FastMCP 3.4.17 or a published flaw asks for it.

| | from | to | why |
|---|---|---|---|
| FastMCP | 3.2.4 | 3.4.17 | the newest 3.x (2026-12-22); its flaw GHSA-7xgj-8392-5q4r; needs Starlette 1.0.1 and certifi 2026.10.19 |
| `mcp` | 1.27.0 | 1.30.0 | the last 1.x; 8 flaws, 5 of them in 1.29.1 too. The HTTP server never dropped a session (CVE-2026-59951) |
| Starlette | 1.0.0 | 1.11.2 | 5 flaws: CVE-2026-48710 (fixed in 1.0.1), and others fixed in 1.1.0, 1.3.0 and 1.3.1 |
| certifi | 2026.4.22 | 2026.11.20 | it held root certificates withdrawn in October (PYSEC-2026-4320); every request to Onedata is checked against it |
| OpenTelemetry | 1.43.0 | 1.46.2 | 2 flaws in reading the caller's trace header, which this server does when telemetry is on |
| anyio, urllib3 | 4.13.0, 2.7.0 | 4.14.2, 2.8.1 | 2 and 3 flaws; they carry the requests to Onedata and to the telemetry collector |
| authlib, cryptography, dnspython, docutils, joserfc, pydantic-settings, PyJWT, python-multipart | | the newest | 42 flaws in all, none in code that this server runs: sign-in, forms, mail addresses, help texts |

- **Not FastMCP 4:** it drops the sessions that this server's memory rests on (`session_memory.py`).
- **CVE-2026-48710,** read in the advisory GHSA-86qp-5c8j-p5mr: a malformed `Host` made `request.url.path` differ from the path that was served, so a check of the path could be passed by. All versions up to 1.0.0. This server checks no path, and its guard refuses such a `Host`; the update is right all the same.
- **Bounds in `pyproject.toml`:** `fastmcp==3.4.17`; `mcp>=1.30.0,<2` and `starlette>=1.3.1` are new, since the code imports both and an installation without the lock file is not held by it.
- **Left: `claude-agent-sdk` 0.1.72,** CVE-2026-96620, fixed in 0.2.121. The flaw is in its option `resume`, which the panel does not use, and the server does not use the package. Another version brings another Claude Code, and so other results of the panel's Claude configs.
- **How it was looked up:** PyPI's own record of each locked name and version, 101 packages, this project's left out. 65 different flaws in 16 packages before; one, the above, now.

## What the update changed by itself

The published definitions did not move: `tools/list` is the same byte for byte over stdio, HTTP and in process, with the preview flag and without, and so is every surface hash. `initialize` differs in FastMCP's version alone. Two things did break, silently:

1. **A wrong input name got the validator's raw text again** (M-133). FastMCP 3.4 wraps the validator's error in one of its own, so the middleware `InputNames` no longer recognised it. 15 unit tests failed; it now reads the cause.
2. **FastMCP's own guard of Host and Origin stood before ours.** On by default since 3.4.14 for a server started on a loopback address, it answers 421 where this server's documented answer is 403, and it knows nothing of `MCP_DNS_REBINDING_PROTECTION=0`, so a host that had switched the check off was locked out. One test of the harness failed. It is switched off: one guard, ours, as before.

20 answers and refusals were compared after these two repairs, as a client reads them: the same bytes.

**New limits over HTTP,** from `mcp` 1.30, kept at their defaults: a session with nothing in flight and no open stream for 30 minutes ends, and the client begins a new one; at most 10,000 sessions; at most 4 MiB in one request, so `create_file` takes no larger content over HTTP. The session's memory lasts ten minutes, so it loses nothing by the first.
