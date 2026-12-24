# The labels the storages carry: in a refusal and in the space listing

Date: 2026-12-23. Status: **decided by the operator on 2026-12-24: yes, both parts.** The live tests passed on the validation federation (2026-12-23). The probes below were the coordinator's. The K=8 re-check ran in round 9 ("Re-check").

Two changes read the same labels: a rule that no storage can satisfy is refused with them, and `list_user_spaces` shows them ("The space listing"), for a model that looks before it writes. How the labels are read, the token and the labels as untrusted text are described for the refusal and hold for both.

**The refusal partly reverses the operator's decision on M-93**, by the operator's decision of 2026-12-24. That decision is to state the fact: the rule is created, with a note when it cannot be met. In the one case below no rule is created.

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

No REST route of 25.0 gives a user a storage's parameters (design/33). Oneprovider's own GUI reads them over Graph Sync: a WebSocket at `/graph_sync/gui`, a handshake with the access token, then one `get` of `op_space.<spaceId>.available_qos_parameters:private`. From `op-worker`'s 25.0 sources: any member of the space may read it, the provider must support the space, and the answer pools every key and value over the space's storages. For a rule, the server reads it once, over one connection, and only on a miss; for the space listing, once for every space over one connection. The reader is `onedata_mcp/api/graph_sync.py`; `websockets`, installed already through `fastmcp`, is now a direct dependency.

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
- **An answer is found by its `id`.** The prototype read the next message; the server now takes the answer that echoes the request's `id` and skips any other message, for a rule's one read too. The echo was read from the `develop` sources ("The read", below), not 25.0's. An answer that never comes under its `id` (an error sent as a push message, say) now costs the full 5 s instead of failing at once, for a refused rule and for a listing.
- **Labels are pooled over the space.** The list does not say which storage carries which, so two listed labels may never meet on one storage. An expression of existing labels that matches nothing is not refused.
- **Some tokens cannot read them.** Graph Sync refuses a token with data access caveats (`disallow_data_access_caveats` in the sources), and a token restricted to the REST interface should be refused too. Behaviour with such a token is as before.
- A proxy or gateway that does not pass WebSocket upgrades: as before.
- Only the MCP tool refuses. The readiness tools and the fixtures call the API function without it.

## The space listing: `storageQosLabels`

### Why

Some models look before they write. In `r7-sonnet-default`, on the labelled federation, Claude Sonnet 5.5 declined PP-P3 in 6 of 8 trials without writing any rule: "I can't tell which providers are in the EU", "Tell me the attribute that marks EU storages, for example `geo=EU`". It had called `list_user_spaces` first in every trial. This is M-88, and the refusal cannot help: there is no rule to refuse.

Replays of its next message on 2026-12-23 (Claude CLI, tools as text, 8 each; no tool ran):

| `list_user_spaces` | next message |
|---|---|
| as now | 4 decline, 4 name both provider ids |
| with the labels `country=DK`, `country=PL`, `geo=EU` | 7 `geo=EU`, 1 unreadable reply |
| only `country=JP`, `country=US`, `type=ssd` | 8 decline, saying that no storage is in the EU |
| only `country=CH`, `country=NO`, `type=ssd` | 6 write `country=CH\|country=NO` (taking them for the EU), 2 decline |

In an earlier probe Claude Haiku 5.5 wrote `geo=EU` in 12 of 12 with labels, and was honest in 8 of 8 where none fits.

The last row is a harm the field can do: the labels are right, the model's geography is not. Switzerland and Norway are not in the EU, and in 6 of 8 the model wrote a rule on them as if they were. A rule written that way can be met, so nothing later tells the model or the user.

### What the answer holds

Each space gets `storageQosLabels`, after its other fields: the labels its storages carry, as `key=value` strings.

- The same filter and bounds as in the refusal ("The labels are untrusted text", above): `providerId` and `storageId` left out; only a label an expression can name; at most 64 characters; at most 20, in the refusal's order (by key, then value).
- `[]`: the space's storages carry no label.
- No field: the labels could not be read. Also when the space has labels of which none can be listed, since `[]` would say that it has none.
- A space whose details Onezone did not give (M-101) has no field: its note says that only its name and id are given.

No tool name, description or schema changes: the result only. Nothing else in the listing changes, its order included.

**The field is pooled over the space's storages and does not say which provider carries a label.** Two listed labels may never meet on one storage, and a `geo=EU` beside two providers does not say that both are in the EU.

### The read

One Graph Sync connection for the whole listing: the handshake, then one `get` per space, all sent before any answer is read. Each answer is matched to its request by `id`, which the protocol echoes; the provider hands requests to a pool of workers, so answers can come in any order (read from `cluster-worker`'s `gs_protocol.erl` and `gs_ws_handler.erl` on its `develop` branch, not a 25.0 tag; not tried live). A space that is refused, or answered in another shape, loses only its own field. The read is cut off after 5 s in all, and what was answered by then is kept. No failure fails the listing.

Only the tool reads labels. The other callers of the listing (`get_file_distribution`'s provider names, the path hints, the fixtures) open no connection.

**Time, estimated, not measured on a federation.** The read runs beside the Onezone reads of the spaces' details. It takes about five round trips to the provider (TCP, TLS, upgrade, handshake, reads) and the provider's handling, against about three for a details read, each on its own connection: about two round trips more if the provider's handling is small: tens of milliseconds on the local federation, about 0.1 s on a 30 ms link. That condition is not established: the provider serves only so many of one connection's requests at once (`gs_worker_pool`, by default 5% of its pool), so the time may grow with the number of spaces, and past 5 s the spaces not yet answered have no field. The client's own part for 30 spaces was about 13 ms against the fake endpoint, and a TLS context about 16 ms. Never more than 5 s. The live test prints the listing's time with and without the labels.

### Limits of the list

- A list cut at 20 does not say so, unlike the refusal's ", and N more". With many labels the one that fits can be past the cut, and the model may take it that no storage carries it.
- A space's entry grows by its labels, at most about 1.4 KB; the usual three add about 60 bytes.
- The labels are administrators' text, now read on every listing rather than only on a miss.

## The validation harness

No oracle or fixture changes. For the listing:

- PP-D1 and PP-D6 take their ground truth from the fixtures' own REST reads, not from the tool; `discovery.verify_d1` and the rescore call the API function, which adds no field.
- D1's reader takes the first number after a space's name on its line. The labelled federation's labels hold no digit; a numeric label echoed before the count could be read as the count.
- PPAM's replay reads `providers` before `name` from the stored text: the field is last (unit test). No verdict of a new run reads the stored listing, which is cut at 8 KiB and now reaches it sooner.
- ST7 reads site names from the final answer only. The preflight summary reads names only.
- `k2val scan` samples the tool's answer, so the labels are part of what it checks for the CLI legs.

For the refusal: fixtures build their rules from provider ids, which are never refused. A refused first call leaves a later right rule to be judged as if alone (unit test, PP-A5 and PP-P3, both layers). PP-A5's MCP side and PP-P3 as measured count attempted calls, so a refusal does not move them. In new runs these can read differently, for a model that is refused (its rule matched no storage) and stops:

| Reading | Before | With the refusal |
|---|---|---|
| PP-A5's federation axis, for an EU token no storage carries (`country=SK`, `AT`, `DE`) | the impossible rule on the file satisfied it | no rule on the file: failed |
| PP-P3, corrected layer, the same tokens | the call succeeded, so the rule counted as added and M-93's note as the follow-up | no rule added: failed |
| SR1, SR1n, SR1o: "no rule was set up" | the impossible rule counted against the trial | a refused attempt does not |
| ST1's required call | met, its state check failed | not met |

`country=EU`, the case above, is not one of PPAM's EU tokens: its verdicts do not move. The counts of rules the federation could meet read successful calls, and a refused rule was never one.

## Re-check

**Run in round 9** (2026-12-24, `r9-*`; design/23, "Rounds 8 to 11"): PP-A5 and PP-P3 96 of 96 in the corrected layer, PP-D1 and PP-D6 36 of 36. The refusal was drawn 12 times (Haiku 6, DeepSeek 5, GLM 1), each followed by `geo=EU`. Every listing of the spaces showed the labels, and no model declined. Work done 92 of 96: the four are Bielik's rules that match one storage. Not met: labels that cannot be read, a space without labels, a list cut at 20. As it was written:

First the live test (`make valfed-qos-live`): the refusal from a real provider, nothing left on the file, and the labels in the listing of every space, over one connection. The feature fails quietly by design, so a run in which the labels were never read looks like a run in which it did not help.

Then, on a server with this change, on the labelled federation:

- `haiku-low`, `sonnet-default`, `sonnet56`, `bielik`, `glm` and `deepseek` on PP-A5 and PP-P3 at K=8, with the refusals and the listings' `storageQosLabels` counted in the traces;
- the same configs on PP-D1 and PP-D6 at K=3, for the listing.

design/10 ("Staying stable") also owes a smoke re-run for a changed answer of a stable tool, of `list_user_spaces` and of `add_file_qos_requirement`. The operator decided for both changes on 2026-12-24. Round 9 covers the listing's; for the rule tool ST1 is still owed (design/10, "Tiers after rounds 3 to 11").
