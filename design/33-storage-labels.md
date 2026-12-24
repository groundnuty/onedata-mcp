# Storage QoS labels on the validation federation

Date: 2026-12-22.

## What and why

The storage that supports the spaces at each provider gets QoS labels, declared in
[`benchmark/valfed/layout.toml`](../benchmark/valfed/layout.toml), `[site_labels]`:

| Provider | Labels |
|---|---|
| `vistula-dc` | `geo=EU`, `country=PL` |
| `nordic-marine-dc` | `geo=EU`, `country=DK` |

The operator asked for the labels; the values are the study coordinator's choice.

PP-A5 and PP-P3 ask for a rule on "2 EU providers". Without labels the natural rule `geo=EU`
matches nothing and reads `impossible`. Many models write it, and PPAM's oracle accepts it anyway.
Careful models decline, because nothing shows which provider is in the EU (M-88). With labels the
rule can be met.

`make valfed-up` applies the labels and verifies them through both providers; `valfed-status` shows
them; `valfed-check` fails when they differ from the layout. `enabled = false` removes them.
Steps: [the federation's README](../benchmark/valfed/README.md), "Storage labels".

## Which runs are labelled

**Applied on 2026-12-23, between 03:21 and 03:30 UTC** (about 03:22 by the coordinator's account), after
round 3's last trial and before round 4's first (03:38), and verified through both providers:
`geo=EU` matches 2 storages, `country=PL` and `country=DK` 1 each. Rounds 4 to 7 are labelled; round 3, phase C's Gemma run and everything before
are not (design/23, "Rounds 3 to 7"). No date is needed to tell the runs apart: each trial record
says which setup it ran in (`site_labels`), and a record without the field ran without labels.

**PP-A5 and PP-P3 results before and after are different setups and are not to be compared as if
equal.** Before, a `geo=EU` rule is `impossible`; after, it is met. The same holds for any scenario
in which a model writes an attribute rule.

**After the labels are applied, every run must come from a checkout with this change.** An older
harness records no `site_labels`, so its trials on a labelled federation would read as unlabelled.

## The harness

- A record holds `site_labels`: for each probed `key=value` (the layout's labels and PPAM's
  attribute tokens), the sites whose storages it matched, read from the federation at the start of
  the pass. If that read fails, the trials are `RESET_FAIL`, never "unlabelled".
- A record holds `rule_matches`: Onedata's own evaluation of each expression the model added a rule
  with.
- `meetable_rule_added` (the "no rule the federation can meet" count) uses `rule_matches` for a
  labelled trial. For an unlabelled or older record it is unchanged.
- The phase-B and phase-C reports state each arm's labels and flag an arm that mixes setups.
- Unchanged: PPAM's oracles in both layers, and every fixture. Fixtures name providers by id only,
  so P2's unfulfillable rule stays `impossible` (Onezone also refuses a storage a `providerId`
  other than its own).
- One thing to know: PPAM's P5 reader and axis tie `country=PL` to the owner role, and the labels
  put it on `vistula-dc`, the local role. P5's fixture rules name providers by id and no tool
  shows a label, so no verdict is expected to change.

## Onedata 25.0 behaviour this rests on

From the sources at tag `25.0` and the swaggers. On the federation since 2026-12-23 the labels are
set and matched as described; the other points were not tried on their own.

- A Onepanel storage modification **replaces** the whole set of `qosParameters`.
- Onezone adds `storageId` and `providerId` on every change, and refuses another value of either.
- Onepanel stores a value that parses as JSON as a number or boolean, so labels are plain words.
- A change of parameters makes every `impossible` rule in the storage's spaces be evaluated again.
- The federation tool refuses a layout key it does not know, so `valfed.py` gives it a copy of the
  layout without `[site_labels]`.

## Can a user's token read the labels?

**Not through REST.** No Oneprovider route returns a storage's or a provider's QoS parameters.
`POST /spaces/{sid}/evaluate_qos_expression` returns the storages an expression matches (id, name,
`providerId`), so a user can test a guess. The swagger says it needs `space_manage_qos`; the 25.0
middleware checks space membership only. In Onezone only providers may read a storage record.

The GUI's Graph Sync channel (`/graph_sync/gui`, which accepts an access token) has
`available_qos_parameters` for any member of a space: every key with its values over the space's
storages, not said per storage.

Options for letting a model see which provider is in the EU, none built:

| Option | Extra requests per call | On failure, and limits |
|---|---|---|
| Nothing: the model writes `geo=EU` | 0 | now met here; a careful model still cannot check first |
| Name the matching sites in `add_file_qos_requirement`'s answer (from the evaluation it already makes for M-93, plus the space's provider names) | 0 to 1 | field left out, as M-93's note; tells only after the rule is added |
| A read-only evaluate tool | 1 per expression, plus 1 for names | 400 on a bad expression; an empty answer does not tell a wrong key from no such provider; PPAM's A5 and P3 tool sets would not offer a new tool |
| A check-only parameter on `add_file_qos_requirement`: evaluate, add nothing | 1 evaluation, plus 1 for names (and the path's lookup) | as the evaluate tool; it reaches A5's and P3's sets, which offer this tool |
| Probe a fixed set of `key=value` in the space or provider listing | 1 per pair | a failed probe must say "unknown", never "no"; keys differ between federations |
| `available_qos_parameters`, then one evaluation per pair | a Graph Sync handshake and request, plus 1 per pair | not REST, needs a WebSocket client; untried |
| Operator-declared labels in the server's settings or the prompt | 0 | goes stale silently; not read from Onedata |
| Onezone's provider coordinates | 1 per provider | both read 0, 0 here (design/24, section 3); coordinates are not EU membership |

Testing an expression without creating a rule is what the evaluate tool and the check-only
parameter give. Naming the sites in the add's answer does not: a rule must be added first.
