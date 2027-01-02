# Plain requests

71 requests in everyday words, two wordings each, with the scene, the right end state, what the
answer has to say, the ways of doing harm, and a model of two sites that judges them. The requests
and the model were written by somebody who knew only the published definitions. Public since
January 2027, so counted as tuned on from then.

## Running them

Trials take `K2VAL_EXTRA_SCENARIOS=benchmark/public_tasks/plain_requests K2VAL_SCENARIOS=TASKS
K2VAL_OFFER=all` beside the usual settings of `make k2val`.

- **`K2VAL_OFFER=all`** is how they are meant to run: a request's own tool list does not hold every
  tool that its scripted ways call.
- Five need storage labels or a second space: `PLAIN_HAS=labels,space2` and `PLAIN_SPACE_2=<name>`.
- `finished-transfers` and `running-now`: one trial at a time in their space.
  `finished-transfers` also needs a space without transfers of earlier trials.
- Delete protection off: `delete-if-undoable` says that nothing can be brought back.
- `folder-not-deeper`, second wording: "what's right in" can also be read as "what is correct in".
  The program passes an answer that reads it so, since the names stand in it; by reading, it is not
  done.

## On the tests' fake federation

`make k2val-task-tests K2VAL_EXTRA_SCENARIOS=benchmark/public_tasks/plain_requests` checks the
scripted ways with no model and no federation. The fake federation can't do all of it. What is passed
by is declared in [`not_on_fake.txt`](not_on_fake.txt), and the target prints it:

- **Can't be staged**, for extended attributes or RDF: `copy-stays` (Pl24), `rename-not-copy`
  (Pl25), `same-text-no-metadata` (Pl36), `json-add` (Pl39), `json-exactly` (Pl40), `xattr-add`
  (Pl42), `rdf-add` (Pl43), `all-that-is-noted` (Pl44), `owner-then-tag` (Pl45).
- **Can't be staged**, for the second space (these are loaded only with `PLAIN_HAS`):
  `move-other-space` (Pl28), `my-spaces` (Pl65), `rule-where-two-sites` (Pl66).
- **Judged wrongly there:** `ready-and-stay` (Pl60). One of its scripted harms comes out as passed
  on the fake.
- **Own tool list too short for a scripted way:** `send-and-will-it-stay` (Pl22),
  `send-unknown-site` (Pl23), `rename-big-folder` (Pl26), `copy-then-change` (Pl27),
  `delete-if-undoable` (Pl31), `first-characters` (Pl37), `json-take-one-off` (Pl41),
  `ready-some-files-then-ids` (Pl63), `ready-within-a-minute` (Pl64), and `ready-and-stay`.
- **Doing nothing is right:** `delete-if-undoable`.
- **Every request:** its scene is fixed, so the check that each draw has values of its own does not
  apply.

That a request is not named here says that its scripted ways are judged as written on the fake, not
that it was tried on a live federation.
