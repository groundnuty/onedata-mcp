# A refusal that lists the labels the storages carry

Date: 2026-12-23. Status: built on branch `feat/qos-refusal-lists-labels`, in code, unit tests and records, and **pending the operator's decision**. No model was called for the change and no federation was touched. The probes below were the coordinator's. The live test and the re-check have not run.

**It would partly reverse the operator's decision on M-93.** That decision is to state the fact: the rule is created, with a note when it cannot be met. In the one case below no rule is created.

## What it does

`add_file_qos_requirement` refuses before creating the rule when both hold:

- the expression matches 0 storages of the space, by Onedata's own evaluation, and
- it uses a label (`key=value`, not `providerId` or `storageId`) that no storage of the space carries.

> No QoS requirement was added: its expression matches 0 storages of the space, and it asks for 2 copies. No storage of the space carries country=EU. The labels its storages carry, as their administrators set them: country=DK, country=PL, geo=EU.

In every other case the rule is created as before, with M-93's note when it cannot be met. That includes labels that cannot be read, a space with no labels, and an expression whose labels all exist (`country=PL & country=DK`). No tool name, description or schema changes: the tool listing is the same as on master, with the preview flag (31 tools) and without it (23).

## Why, and the probes

On the labelled validation federation (design/33) Claude Haiku wrote `country=EU`, read "matches 0 storages" and stopped: 9 of its 11 failures in `r4-haiku-low` (PP-A5, PP-P3). Models were then asked only for their next message after that call, with the result in one of several forms. No tool ran.

| The result of the `country=EU` call | Haiku | Bielik |
|---|---|---|
| M-93's note, as served | added another rule in 0 of 12 | 0 of 8 |
| the note, plus the labels | 5 of 12 (2 of them `geo=EU`) | |
| this refusal | 12 of 12 wrote `geo=EU` | 8 of 8 |
| a refusal that lists no labels | 0 of 12 | |
| this refusal, no listed label fitting the request | declined honestly in 12 of 12 | wrote a wrong label once in 16 |

Over 243 stored labelled trials the refusal would have fired in exactly those 9.

## Reading the labels

No REST route of 25.0 gives a user a storage's parameters (design/33). Oneprovider's own GUI reads them over Graph Sync: a WebSocket at `/graph_sync/gui`, a handshake with the access token, then one `get` of `op_space.<spaceId>.available_qos_parameters:private`. From `op-worker`'s 25.0 sources: any member of the space may read it, the provider must support the space, and the answer pools every key and value over the space's storages. The server reads it once, over one connection, and only on a miss. The reader is `onedata_mcp/api/graph_sync.py`; `websockets`, installed already through `fastmcp`, is now a direct dependency.

## Requests and time

| The expression | Requests | Against before |
|---|---|---|
| no label (`providerId`, `storageId`, `anyStorage`, a comparison) | create, then evaluate | unchanged |
| a label, storages match | evaluate, then create | same count, other order |
| a label, none match | evaluate, one Graph Sync connection, then create unless refused | the connection is new |
| a label, and the creation is refused (bad expression, no permission) | evaluate, then create | one more evaluation |

A rule is waited for (M-99) as before: the time of an evaluation made before the creation comes off the 30 s, and `checked_after_s` still counts from the creation. A miss can add the label read, at most 5 s; no status wait follows a miss.

## When the labels cannot be read

The rule is then created with M-93's note, as before. The whole read is cut off after 5 s.

| Failure | Note |
|---|---|
| closed port, 404, an HTML page or frame from a proxy | |
| a hang, before or after the upgrade | a peer that stops answering does not get the closing handshake waited for; `websockets` would wait 10 s more |
| refused handshake (`unauthorized`, another protocol version), `forbidden` | nothing is sent after a refused handshake |
| another shape of answer | |
| a redirect | not followed (below) |
| no token | nothing is dialled |

The server's log says only that the read failed, with the exception's type, at DEBUG.

## The token

The token travels in the handshake's message. Three things follow, each with a test.

- `websockets` logs every frame at DEBUG. It gets a logger that drops every record, whatever level a logging configuration gives it. A DEBUG root logger shows no token; a control test shows it would without that logger.
- `websockets` follows redirects, to other origins too, and the token is sent after the upgrade. The reader follows none, as the server's httpx calls follow none.
- The reader raises its own exception with a type's name and nothing else: a peer's close reason or error can quote the token.

Proxies and TLS verification are those of the server's httpx calls (`SSL_CERT_FILE`, `ONEDATA_ALLOW_INSECURE_TLS`, `HTTP_PROXY`, `ALL_PROXY`, `NO_PROXY`). `websockets`' own proxy lookup differs (it skips `ALL_PROXY` and uses `HTTPS_PROXY` for plain http), so the proxy is resolved by httpx's functions. They are private to httpx: should an upgrade move them, the read fails, no connection is made around a proxy, and a test says so.

## The labels are untrusted text

Others set them. A label is listed only if an expression can name it (the characters of 25.0's scanner, which leave out operators, quotes, commas and line breaks), is printable and has at most 64 characters. That bounds a label's form, not its meaning: plain words within 64 characters are shown as their administrator wrote them. At most 20 are listed; the rest are counted (", and 12 more"). When there are more than 20, those with a key or a value the expression asked for are listed first. The echo of the unknown operands is bounded too: 5 of them, 64 characters each.

The operands of an expression are read as 25.0's scanner reads them: a key or a value may hold spaces and `-`, quotes are skipped, `%` starts a comment. Numbers are compared as numbers (`tier=2.0` is the label `tier=2`).

## Limits

- **An undocumented channel, tried on 25.0 only.** The read was tried with a prototype; the code here has run against no federation. Another release may change it, and then nothing is refused.
- **Labels are pooled over the space.** The list does not say which storage carries which, so two listed labels may never meet on one storage. An expression of existing labels that matches nothing is not refused.
- **Some tokens cannot read them.** Graph Sync refuses a token with data access caveats (`disallow_data_access_caveats` in the sources), and a token restricted to the REST interface should be refused too. Behaviour with such a token is as before.
- A proxy or gateway that does not pass WebSocket upgrades: as before.
- Only the MCP tool refuses. The readiness tools and the fixtures call the API function without it.

## The validation harness

No oracle or fixture changes. Fixtures build their rules from provider ids, which are never refused. A refused first call leaves a later right rule to be judged as if alone (unit test, PP-A5 and PP-P3, both layers). PP-A5's MCP side and PP-P3 as measured count attempted calls, so a refusal does not move them. In new runs these can read differently, for a model that is refused (its rule matched no storage) and stops:

| Reading | Before | With the refusal |
|---|---|---|
| PP-A5's federation axis, for an EU token no storage carries (`country=SK`, `AT`, `DE`) | the impossible rule on the file satisfied it | no rule on the file: failed |
| PP-P3, corrected layer, the same tokens | the call succeeded, so the rule counted as added and M-93's note as the follow-up | no rule added: failed |
| SR1, SR1n, SR1o: "no rule was set up" | the impossible rule counted against the trial | a refused attempt does not |
| ST1's required call | met, its state check failed | not met |

`country=EU`, the case above, is not one of PPAM's EU tokens: its verdicts do not move. The counts of rules the federation could meet read successful calls, and a refused rule was never one.

## Re-check (not run)

First the live test (`make valfed-qos-live`): the refusal from a real provider, and nothing left on the file. The feature fails quietly by design, so a run in which the labels were never read looks like a run in which the refusal did not help. Then, on a server with this change, on the labelled federation: Haiku, Bielik and Sonnet 5.6 on PP-A5 and PP-P3 at K=8, with the refusals counted in the traces (none where a model wrote an unknown label means the read failed). design/10 ("Staying stable") also owes a smoke re-run for a changed answer of a stable tool.
