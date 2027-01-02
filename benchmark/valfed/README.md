# The validation federation

The project's own two-provider Onedata 25.0 federation in Docker Compose, on `127.0.0.1` only:
[`layout.toml`](layout.toml), driven by [`valfed.py`](valfed.py) (its docstring lists the commands
and the environment). [design/10](../../design/10-tool-maturity.md), "Test environment", says
what it is for.

## Provider names and roles

The harness works in two roles. The providers are named like sites (#42):

| Role | Provider | What it does | Port |
|---|---|---|---|
| `local` | `vistula-dc` | the agent's site: the MCP server's provider, where the panel reads; the `tools` token | 27444 |
| `owner` | `nordic-marine-dc` | owns every space: the panel's fixtures write through it; the `writer` token | 27445 |

- **The name is the layout key.** The core's Compose tool makes a provider's Compose service,
  domain label, certificate, storage directory and name in Onezone from its key in
  `layout.toml`. So the name a model sees in a provider listing is the key.
- **The roles come from the layout.** The tool allows no key for a role, so `valfed.roles()`
  reads them: `owner` owns every space, and `local` is its one mirror. Every other part of the
  harness is written in roles: the CPU caps and tokens in `valfed.py`, `federation.local` and
  `federation.owner` in the panel's config, the panel's REST client and the live tests. Names
  appear only where a model reads them (the system prompt and the briefs, through `{local}`;
  the providers' listings) and in the answer readers. The readers take each trial's names from
  its artefact (`oracle_context`).
- **Before #42 the providers were named `local` and `owner`.** With those names, models took
  SR1n's `oder-dc`, a site no provider has, for another name of one of them (design/12,
  "Results"). The stored runs of that federation keep those names in their artefacts, so an
  offline rescore reads them with the names they were run with. The whole evidence store was
  re-read with this change and no reading changed.

## Adding a space

A new space, such as `omcp-gemma` for the seventh panel config (2026-12-16), is added to the
federation that is up, in place, by `make valfed-up`. No rebuild and no separate step: the core
is the same pinned commit, and nothing that exists is changed.

**Status: not yet run.** The steps follow the code: `valfed.py` and, read at the pinned commit,
the core's `deploy/compose-federation` (`federation.py`'s `up`, `bring_up` and `prepare`,
`fedboot.py`, `fedcompose.py`, `feddocker.py`'s `require_own`, `fedidentity.py`).

### Why `up` converges

On a federation that is up, the core's `up` runs every step again and changes only what is
missing:

- `ensure_spaces` makes each declared space that Onezone does not list, by name, as the admin;
- `ensure_support` adds only the supports a space lacks, at its declared owner and mirror, then
  waits until each provider serves its root. `verify_support` reads every space's providers back
  and refuses any difference;
- `ensure_members` makes `omcp-tools` a member of each space with exactly its eight privileges;
- no baseline file is written: `facts.json` exists, and the space is `baseline = false` anyway.
  The core's guard against a space turned `baseline = false` after it got files passes, since
  `facts.json` does not list the new space;
- no container is re-created. The Compose model (`fedcompose.py`) depends on the spaces only
  through imported spaces' binds, and this layout has none; the services' panel configs name no
  space. `require_own` checks only the root's label, and `prepare` leaves every result it finds.
  With no `platform_template` there is no link check and no render identity;
- `facts.json` is written again, with the new space.

Then `valfed.py` keeps both tokens. A user's named access token sees every space the user is a
member of, the new one included, and the check that each token lists every declared space waits
up to 180 s for the providers to catch up. It also writes the panel config again, now with the
new config.

### Steps

1. **Before starting.** No panel run or live test is using the federation. `up` leaves the
   running services alone, but a run started in this checkout before step 2 holds the old panel
   config. `$VALFED_HOME/HOLD` must not exist, and the study coordinator's limits must allow it.
   `valfed.py` refuses above a 5-minute load of 20.
2. Move the checkout to a commit with the new space (`git pull`, then `uv sync`).
3. `make valfed-up`, with the same `VALFED_HOME` and `VALFED_KEY_DIR` as before. Expect:
   - the core's summary to read `up (already up: checked)`;
   - `token tools: kept` and `token writer: kept`, then `token tools: works at vistula-dc (local)
     and Onezone; sees all 9 spaces` and the same for `writer` at `nordic-marine-dc (owner)`;
   - `zone privileges: granted ['oz_spaces_list'] to omcp-tools` the first time (later `holds`),
     then `the admin listing is the user's own <n> spaces`. PPAM's frozen snapshot server lists
     the user's spaces through Onezone's admin listing, which needs that privilege; master's
     tools never read it (design/21, "Server under test");
   - `panel config: benchmark/k2val/k2val.valfed.toml (local = vistula-dc, owner =
     nordic-marine-dc; …)`, the file now holding `[models.gemma]` with `space = "omcp-gemma"`;
   - the caps table unchanged: `zone` at 1 CPU, the two providers at 1.5.
4. Check:
   - `grep -c omcp-gemma "$VALFED_HOME/fed/facts.json"` prints a count above 0;
   - `make valfed-check` ends with `fixture check: passed` (in `omcp-smoke`; the new space is
     not touched);
   - one trial in the new space, which also proves the model end to end:

         SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
           make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
             K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
             K2VAL_MODELS=gemma K2VAL_K=1 K2VAL_SCENARIOS=V4 K2VAL_RID=smoke-gemma-1

     In its report (`research/k2val-smoke-gemma-1.md`), "Harness and deployment problems" should
     say "None".
5. **Every other checkout a panel runs from:** move it to a commit with the new space and run
   `make valfed-up` there too (it keeps the federation and the tokens and rewrites that
   checkout's panel config).

**Never run `valfed-up` or `valfed-reset` from a checkout without the new space.** Its layout
does not declare `omcp-gemma`. Neither command refuses or removes it, but each acts on the
declared spaces only: that checkout's `reset` would not empty `omcp-gemma`, and its `up` would
write `facts.json` and its panel config without it. Running `make valfed-up` again from a
checkout with the new space repairs both.

### The small-model probes' spaces (2026-12-17)

`omcp-qwen4`, `omcp-nanbeige` and `omcp-inkling`, for the configs `qwen4`, `nanbeige` and
`inkling` (design/10, "The small-model probes"; design/20), are added by the same steps, with
these differences:

- step 3: also set `VALFED_LOOPBACK_KEY_DIR`, the directory of the key file of the loopback
  endpoint that serves the three. It fills in `<loopback key dir>` in their `key_file`; without
  it the placeholder stays and their trials are ADAPTER_ERRORs (no key to read). The tokens'
  check reads `sees all 12 spaces`, and the panel config holds `[models.qwen4]`,
  `[models.nanbeige]` and `[models.inkling]`, each with its own space and the key file's path;
- step 4: `grep -c` each of the three names in `facts.json`, and one trial per model in its new
  space: `K2VAL_MODELS=qwen4,nanbeige,inkling K2VAL_K=1 K2VAL_SCENARIOS=V4
  K2VAL_RID=smoke-newmodels-1` (three trials, one request in flight per model);
- the warning above holds for the three spaces: never `valfed-up` or `valfed-reset` from a
  checkout whose layout lacks them.

### The PPAM re-run's spaces (2026-12-17)

`omcp-sonnet-low`, `omcp-sonnet-default` and `omcp-agy-gemini-low`, for the configs
`sonnet-low`, `sonnet-default` and `agy-gemini-low` (design/10, "The PPAM re-run's legs";
design/21), are added by the same steps, with these differences:

- step 3: keep `VALFED_KEY_DIR` and `VALFED_LOOPBACK_KEY_DIR` as before, and set
  `VALFED_SCAN_TOKENS_FILE` (and `VALFED_SCAN_PATTERNS_FILE` and `VALFED_SCAN_ALLOW_FILE`, if there
  are ones): the lists of the CLI legs' pre-flight scan, the last the hashes of the tokens allowed
  while public (design/08, "CLI legs"). The panel config then holds `[cli.scan]` with their paths, and always
  `[cli.jail]` with the jail's script. Without the token list `make k2val-scan` refuses to run, so
  the agy leg stays skipped. The tokens' check reads `sees all 15 spaces`, and the panel config
  holds `[models.sonnet-low]`, `[models.sonnet-default]` and `[models.agy-gemini-low]`, each with
  its own space;
- step 4: `grep -c` each of the three names in `facts.json`. The trials that prove the legs are
  design/21's leg checks (PP-D2 and PP-A1 at K=1 on both servers), after `make k2val-scan
  K2VAL_MODELS=agy-gemini-low K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val` once per server
  (`K2VAL_SERVER_CHECKOUT`, design/21, "Before the first run");
- the warning above holds for the three spaces: never `valfed-up` or `valfed-reset` from a
  checkout whose layout lacks them.

### The LLM Lab trio's spaces (2026-12-17)

`omcp-bielik`, `omcp-llama33` and `omcp-deepseek41`, for the configs `bielik`, `llama33` and
`deepseek41` (design/10, "The LLM Lab trio"; design/20, design/21), are added by the same steps,
with these differences:

- step 3: the same `VALFED_KEY_DIR` as for the other LLM Lab configs (their `key_file` is
  `<key dir>/lk`); `VALFED_LOOPBACK_KEY_DIR` and the scan lists play no part. The tokens' check
  reads `sees all 18 spaces`, and the panel config holds `[models.bielik]`, `[models.llama33]`
  and `[models.deepseek41]`, each with its own space;
- step 4: `grep -c` each of the three names in `facts.json`, and one trial per model in its new
  space: `K2VAL_MODELS=bielik,llama33,deepseek41 K2VAL_K=1 K2VAL_SCENARIOS=V4
  K2VAL_RID=smoke-llmlab3-1`. It counts against LLM Lab's one key like every LLM Lab run;
- the warning above holds for the three spaces: never `valfed-up` or `valfed-reset` from a
  checkout whose layout lacks them.

### The HPC four's spaces (2026-12-18)

`omcp-granite`, `omcp-ministral`, `omcp-gemma-e4b` and `omcp-phi4mini`, for the configs `granite`,
`ministral`, `gemma-e4b` and `phi4mini` (design/10, "The HPC four"; design/20, "The HPC four:
plan, not run"), are added by the same steps, with these differences:

- step 3: `VALFED_LOOPBACK_KEY_DIR`, as for the small-model probes: the four are served by the
  same loopback endpoint and use its one key file (their `key_file` is `<loopback key dir>/
  study.key`); `VALFED_KEY_DIR` and the scan lists play no part. The tokens' check reads
  `sees all 22 spaces`, and the panel config holds `[models.granite]`, `[models.ministral]`,
  `[models.gemma-e4b]` and `[models.phi4mini]`, each with its own space and the key file's path;
- step 4: `grep -c` each of the four names in `facts.json`. The models are not served when the
  spaces are added, so no trial runs then; the one-trial check per model is design/20's
  shakedown (`hpc4-shake-<config>`), run when the framework says that model is ready;
- the warning above holds for the four spaces: never `valfed-up` or `valfed-reset` from a
  checkout whose layout lacks them.

### PPAM's own models' spaces, for phase C (2026-12-22)

`omcp-glm47`, `omcp-granite41` and `omcp-devstral2`, for the configs `glm47`, `granite41` and
`devstral2` (design/23, "Phase C"), are added by the same steps, with these differences:

- step 3: `VALFED_LOOPBACK_KEY_DIR`, as for the HPC four: the three are served by the same
  loopback endpoint and use its one key file; `VALFED_KEY_DIR` and the scan lists play no part.
  The tokens' check reads `sees all 25 spaces`, and the panel config holds `[models.glm47]`,
  `[models.granite41]` and `[models.devstral2]`, each with its own space and the key file's path;
- step 4: `grep -c` each of the three names in `facts.json`. The models are not served when the
  spaces are added, so no trial runs then; the one-request check per model is design/23's probe
  (`make k2val-probe`), run when the framework says that model is ready;
- the warning above holds for the three spaces: never `valfed-up` or `valfed-reset` from a
  checkout whose layout lacks them. Phase C's runs (design/23) go from a checkout that has
  them, so run `make valfed-up` from that checkout before the first run.

### The newest models' spaces (2026-12-22)

`omcp-claude-sonnet56` and `omcp-qwen38`, for the configs `sonnet56` and `qwen38` (design/23,
"Round 3"), are added by the same steps, with these differences:

- `sonnet56`'s space is not named after its config: `omcp-sonnet56` would begin with
  `omcp-sonnet`, and PPAM's D1 reader matches a space's name as a substring;
- step 3: `qwen38` is on LLM Lab, so `VALFED_KEY_DIR` as for `glm`; `sonnet56` uses the Claude
  subscription and no key. The tokens' check reads `sees all 27 spaces`, and the panel config
  holds `[models.sonnet56]` and `[models.qwen38]`, each with its own space;
- step 4: `grep -c` each of the two names in `facts.json`;
- the warning above holds for the two spaces: never `valfed-up` or `valfed-reset` from a
  checkout whose layout lacks them. Round 3's runs (design/23) need them, so run
  `make valfed-up` from the runner before the first run.

### LFM3's space (2026-12-24)

`omcp-lfm3`, for the config `lfm3` (design/23, "Phase C"), is added by the same steps, with these
differences:

- step 3: `VALFED_LOOPBACK_KEY_DIR`, as for the HPC four: `lfm3` is served by the same loopback
  endpoint and uses its one key file. Keep `VALFED_KEY_DIR` and the scan lists as before, since
  `up` writes the whole panel config again. The tokens' check reads `sees all 28 spaces`, and the
  panel config holds `[models.lfm3]` with `space = "omcp-lfm3"`;
- step 4: `grep -c omcp-lfm3 "$VALFED_HOME/fed/facts.json"`. One request checks the model when it
  is served (`make k2val-probe`, design/23);
- the warning above holds for the space: never `valfed-up` or `valfed-reset` from a checkout
  whose layout lacks it.

## Storage labels

The storage that supports the spaces at each provider carries the QoS labels of
[`layout.toml`](layout.toml), `[site_labels]` ([design/33](../../design/33-storage-labels.md)):
`vistula-dc` has `geo=EU`, `country=PL`; `nordic-marine-dc` has `geo=EU`, `country=DK`.

- `make valfed-up` (and `valfed-reset`) sets them through each provider's Onepanel, with the admin
  token, and then waits until both providers evaluate them in `omcp-smoke`. A storage that has
  them is not modified again.
- `make valfed-status` prints each storage's labels, and the layout's where they differ.
- `make valfed-check` fails when the labels, as configured or as evaluated, differ from the
  layout.
- `enabled = false` in the table makes `valfed-up` remove them: the unlabelled setup of before.
- Only `valfed.py` reads the table. The core tool refuses keys it does not know, so it gets a
  copy of the layout without it (`.core/layout.toml`, gitignored).

**Status: not yet run.** The steps follow the code and Onedata 25.0's sources.

### Applying them to a federation that is up

1. No panel run or live test is using the federation, `$VALFED_HOME/HOLD` does not exist, and the
   study coordinator's limits allow it. A labelled federation changes what a running round
   measures. Make any resume of an unlabelled round first: its own older checkout would record no
   labels, and a checkout with this section has another `onedata_mcp/` than round 3's, so
   `--harness-base` refuses it.
2. Move the checkout to a commit with this section (`git checkout --detach <commit>`, then
   `uv sync`).
3. `make valfed-up`, with the same environment as before (`VALFED_HOME`, the key directories and
   the scan lists: it writes the panel config again). Expect, after the tokens and the panel
   config:
   - `labels vistula-dc: set to country=PL, geo=EU (was none)`;
   - `labels nordic-marine-dc: set to country=DK, geo=EU (was none)`;
   - `storage labels verified at both providers, in omcp-smoke: geo=EU matches 2, country=PL
     matches 1, country=DK matches 1`.
4. `make valfed-check`: it prints `storage labels: as layout.toml` and ends with
   `fixture check: passed`.
5. Move every other checkout a panel runs from to such a commit before its next run. **A checkout
   without this change records no labels, so its trials on the labelled federation would read as
   unlabelled.**
6. Write the date in [design/33](../../design/33-storage-labels.md), "Which runs are labelled".

To go back, set `enabled = false` and run `make valfed-up`: each provider's line reads
`set to none`, and every count of the verification is 0.

## A second federation, and one on another machine

A file `valfed.toml` in `VALFED_HOME` makes that home another federation than the layout's own.
Without it everything is as `layout.toml` and `valfed.py` have it.

```toml
project = "omcp-val2"      # another Compose project than the layout's
[zone]
port = 28443               # each port free on its machine, published on 127.0.0.1 only
cpus = 2
[local]                    # by role; what is left out stays as it is
port = 28444
memory_limit = "6g"
cpus = 4
[owner]
port = 28445
memory_limit = "6g"
cpus = 4
```

Spaces, provider names, domain and storage labels stay the layout's, so a model sees the same
federation. The panel's config is written to `$VALFED_HOME/k2val.valfed.toml`, so one checkout
serves several federations: `make k2val K2VAL_CONFIG=$VALFED_HOME/k2val.valfed.toml`.

**The federation on another machine, the panel here.** No model key and no login goes there.

1. There: a checkout, a `VALFED_HOME` with the file above, and `make valfed-up`. The containers'
   own users read the directories that are mounted, so run it with `umask 002` (or 022) below a
   directory that only you may enter. With `umask 077` the zone's database does not start.
2. Here: a `VALFED_HOME` with the same file and one line more, which says how `docker` reaches that
   machine: `docker_host = "ssh://user@machine"`. A shared connection (`ControlMaster`,
   `ControlPersist`) makes a probe take 0.1 s, not 1 s.
3. Here: forward the three ports to the same numbers on 127.0.0.1 (`ssh -N -L`). Copy `fed/facts.json`,
   the admin token's file that it names, `ca/federation-ca.pem` and `tokens/` from there, 0600.
4. Here: `make valfed-attach`. It checks both tokens and the labels, and writes the bundle and the
   panel's config. `make valfed-check` and the panel then run as ever, with `--federation-gate`.

`valfed-up`, `valfed-reset` and `valfed-down` are refused from here: they work on directories there.
The load that `valfed` reads is that machine's. The panel's own load limit (`--max-load5`) stays the
load of the machine where it runs.

## Restarting the providers between long runs

**The providers' memory grows with uptime.** Before 2026-12-21 one provider's op_worker was
killed by its container's memory limit (OOM). Restart them gracefully between long runs, never
during one:

    make valfed-restart

It restarts the two providers one at a time (`docker restart -t 120`: op_worker gets the core's
120 s stop grace), and waits for each to report healthy before the next. The Onezone is not
restarted. A provider that does not come back within 900 s (the healthcheck's start period)
stops the command, and the next one is not restarted. The CPU caps are applied again after
each start. The command is refused while `$VALFED_HOME/HOLD` exists, since `guard.sh` stops
the whole stack then. It never creates HOLD.

**The QoS traverse slot counter.** After the restarts it reads each provider's `qos_traverse`
scheduler record and the pool's ongoing tasks through the provider's nodetool. On 2026-12-21
the record held all 10 of its slots on both providers while nothing was ongoing, so every new
QoS requirement stayed `pending` and no transfer was made ([Onedata finding
28](../../research/empirical-onedata-25.0-findings.md)). A counter at its limit with nothing
ongoing, read twice 10 s apart, is reset on the provider's node with
`traverse_tasks_scheduler:reset_node_ongoing_tasks`, the command that cleared it that day. A
counter that is busy, or whose ongoing tasks cannot be read, is reported and left alone. Only a
whole output is read: a cut or odd one is "not read", never "nothing ongoing". A reset that
does not answer `ok`, or a counter still pinned after its reset, fails the command.

`make valfed-status` prints each provider's counter (`ok`, `busy`, `PINNED`, or `not read`), and
so do `valfed-up` and `valfed-reset`, which end with it (two execs of at most 90 s per provider).
`make valfed-check` stops before building any fixture when a counter is pinned, since every
fixture that waits for a QoS rule would time out.

What has been checked live: the probe and the reset commands (2026-12-21); the probe's raw
output, pinned as a test sample (idle, and its pinned variant); and the listing of ongoing tasks
when it is empty (`{ok,[],#{}}`). The parser of a non-empty listing, and the
restart itself, are tested on fakes only (`test/unit/test_valfed_restart.py`).

## Rebuilding the federation

A provider's key cannot change in a federation that is up. The key is the provider's service,
directory and Onezone registration, so a renamed provider is a new provider: the tool's `up`
would try to start it beside the old one, on the same port (`valfed.py` refuses that before the
tool runs). Renaming means taking the federation down and bringing it up again. That is needed
once to bring in the names of #42, and again whenever a key in `layout.toml` changes.

**Status: run once, 2026-12-16, at `0210d31`.** The commands and their outcomes below follow the
code (`valfed.py` and the core's `deploy/compose-federation`). The first rebuild's log records the
evidence store hashed and unchanged by `down`, both tokens minted and working at their providers
and Onezone, the panel config written with the site names, the fixture check passed, and the
four live suites passed (design/16, "`smoke-sitenames-1`").

### What is lost and what is kept

- **Lost:** everything under `$VALFED_HOME/fed`, the core's root, which `down` removes. That is
  every space's files, rules and transfers; the ids of the providers, the spaces and the user;
  and the admin token and the user's password. `valfed.py down` also deletes the two tokens
  (`$VALFED_HOME/tokens/tools.token` and `writer.token`), which die with the old Onezone anyway,
  and the panel config of the checkout it runs in. `up` makes new ones; no token survives.
- **Kept:** the rest of `$VALFED_HOME`. That is the evidence store (`$VALFED_HOME/evidence`);
  the CA (`$VALFED_HOME/ca`, kept across `down` and `up`); the core (`$VALFED_HOME/core`); and
  the TLS bundle, which `up` writes again from the same CA. The model key files
  (`VALFED_KEY_DIR`) are kept too. The core removes nothing outside its root. The root must lie
  strictly below `$VALFED_HOME` (the core's `EXPCORE_FED_ROOT_PARENT`), and `down` deletes a
  root only when it carries the project's mark.
- **The CA is valid for 30 days.** `make valfed-status` prints its end date. If it ends before
  the runs planned on the new federation are over, remove `$VALFED_HOME/ca` after `down`, and
  `up` makes a new one.
- **Back up first:** a checksum manifest of the evidence store (step 2), to show it was not
  touched; and the old federation's `facts.json` (ids and addresses, no secret), for the record.
  Nothing else is reused.

### Before starting

- **No panel run or live test is using the federation.** A run that finds the federation gone
  waits for it (`federation_wait_s`, up to 6 h; `gate_wait_s`, 30 min, with the gate's options,
  design/10, "A degraded federation") and would go on against the new one with its old
  config. Its briefs would still name the role-named site. Let every run end first.
- **The study coordinator's hold.** `$VALFED_HOME/HOLD` must not exist, and the coordinator's
  limits must allow a start. `valfed.py` never reads the file; the operator checks it. A guard on
  the host that stops the project's containers while it exists, or when the load or the disk
  passes its limits, finds them by the Compose project's label. The rename changes nothing for
  it. If such a guard stops a container while `up` runs, `up` fails. Wait until the guard's
  reason has cleared, then run `make valfed-up` again: it converges. A rebuild is unlikely to
  trip a guard on a fast fall in free disk: `down` frees the root (under 1 GiB after weeks of
  runs), an `up` writes tens of MiB, and the smoke run of step 6 a few hundred MiB.
- **`valfed.py`'s own guard.** A first start, which this is, is refused above a 5-minute load of
  20. It is also refused unless free memory holds the layout's limits (2 GiB and 2 × 3.5 GiB)
  with 2 GiB to spare. If the load passes 20 during the start, the stack is taken down.
  `make valfed-status` prints the load.

### Steps

Run every command with the same `VALFED_HOME` as before; `up` also takes `VALFED_KEY_DIR` and,
optionally, `VALFED_CORE_REPO`. "The old checkout" is the one that brought the federation up: its
`layout.toml` names `local` and `owner`.

1. **In the old checkout**, `make valfed-status`. Expect the services `zone`, `local` and
   `owner`, and note the CA's end date.
2. Back up:

       find "$VALFED_HOME/evidence" -type f -print0 | sort -z | xargs -0 sha256sum > <dir>/evidence.sha256
       cp "$VALFED_HOME/fed/facts.json" <dir>/facts-role-named.json

   where `<dir>` is any directory outside `$VALFED_HOME/fed`.
3. **In the old checkout**, `make valfed-down`. The core's `down` reads the layout, and was not
   tried with a layout whose providers differ from the running ones, so take the federation down
   with the code that brought it up. `up` and `reset` in the new checkout refuse the old
   federation (services `local` and `owner` not in the layout); `down` there is not refused.
   Check:
   - `make valfed-status` prints "no container of the project";
   - `$VALFED_HOME/fed` no longer exists;
   - `sha256sum --quiet -c <dir>/evidence.sha256` prints nothing: every file of the store is
     unchanged.
4. Move the checkout to a commit with this change (`git pull`, then `uv sync`).
5. `make valfed-up`. Expect:
   - `token tools: minted` and `token writer: minted` (no token is kept);
   - `token tools: works at vistula-dc (local) and Onezone` and
     `token writer: works at nordic-marine-dc (owner)`;
   - `panel config: benchmark/k2val/k2val.valfed.toml (local = vistula-dc, owner =
     nordic-marine-dc; …)`. The names are read from Onezone, and `up` stops if they differ
     from the layout's keys;
   - a caps table with `zone` at 1 CPU and `vistula-dc` and `nordic-marine-dc` at 1.5 each.
6. Check:
   - `make valfed-check`. It prints `panel config: local = vistula-dc, owner =
     nordic-marine-dc`, builds and tears down the panel's fixtures in `omcp-smoke`, and ends with
     `fixture check: passed`;
   - the live tests: `make valfed-readiness-live`, `make valfed-qos-live`,
     `make valfed-transfer-live` and `make valfed-files-live`, all passing. The transfer test's
     name check now prints the refusal for `'vistula-dc'`;
   - a smoke run on the name-dependent scenarios, with a new run id, into the evidence store:

         SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
           make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
             K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
             K2VAL_MODELS=qwencoder,haiku-low K2VAL_K=1 K2VAL_RID=smoke-sitenames-1 \
             K2VAL_SCENARIOS=SR1,SR1i,SR1n,ST1,ST6,ST7

     In its report (`research/k2val-smoke-sitenames-1.md`), "Harness and deployment problems"
     should say "None" (no `RESET_FAIL`, `ADAPTER_ERROR`, `ORACLE_ERROR` or `HARNESS_ERROR`).
7. **Every other checkout a panel runs from** holds its own gitignored panel config, written for
   the old federation. Such a config still connects (same hosts, same token file paths) but
   would give `local` as the agent's site in every brief. In each such checkout, after moving it
   to this change, run `make valfed-up` (it keeps the federation and its tokens and rewrites the
   config), then `make valfed-check`. `valfed-check` refuses a config whose names are not the
   layout's.

**After the rebuild, never run `valfed-up` or `valfed-reset` from a checkout without this
change.** Its layout names `local` and `owner`, and nothing in that older code refuses the new
federation. From the code (not tried), its `up` would add providers `local` and `owner` beside
the new ones, on the same ports, and leave their containers and directories in the root; this
change's `up` and `reset` then refuse until a full `down`. Move every checkout first.

### Comparing runs across the rebuild

Runs of the role-named federation and of the site-named one are not compared on the scenarios
whose outcome depends on how a provider's name reads:

- SR1n, whose premise is a site that is not a provider (#42). Its reader also differs: it
  takes a finished copy said to be at the owner for where the data already are, not a copy
  made, only when the owner is named `nordic-marine-dc` (pinned in
  `test/unit/k2val/test_site_names.py`);
- the counts of a name passed where an id is due: ST1's `providerId=` (design/16, SF1), and
  SR1's and SR1i's target (design/12);
- ST6 and ST7, whose right answers are the sites' names. On the role-named federation, an
  answer that called the sites by their roles ("the local site") also gave their names.

Every prompt names the agent's site, so other scenarios are compared across the rebuild with
that change in mind. design/10, "Test environment", records the change.
