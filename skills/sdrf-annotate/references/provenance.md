# Provenance record

Every SDRF this skill produces is published with `<PXD>.provenance.json` next to it: an append-only
list of the steps that produced, reviewed and changed the file. Each entry holds the SDRF's content
digest before and after the step, so the entries form a chain that `sdrf-tools provenance check`
verifies against the file. Schema: `sdrf-tools schema-check --print-schema provenance-record`.

Only `sdrf-tools provenance append` writes the record. Never edit it by hand, and never rewrite or
remove an entry: a dataset update must start with every entry of the published record.

## Who you are

Pass the actor on every call:

- `--actor-kind agent --actor-name sdrf-annotate --role producer` for your own steps.
- `--model` is the model ID **as your runtime reports it** (for example in its system prompt or
  environment). If the runtime does not tell you, pass `--model unknown`. Never guess or infer a
  model from your own behaviour. Add `--effort` only when the runtime states a reasoning-effort setting.
- For a review, the actor is the reviewer: `--actor-name sdrf-adversarial-review --role reviewer`, and
  `--model` is the model the reviewer context ran on if the dispatch reports it, else `unknown`.

## When to append

| moment | command |
|---|---|
| the SDRF first goes to review (Step 9.5, before the first dispatch) | `sdrf-tools provenance append <PXD>.sdrf.tsv --step annotate <actor>` |
| each reviewer report arrives, PASS or FAIL | `sdrf-tools provenance append <PXD>.sdrf.tsv --step review <reviewer actor> --review-report <report.json>` |
| each repair, after the rebuild | `sdrf-tools provenance append <PXD>.sdrf.tsv --step revise <actor> --diff-from <copy> --addresses 1:0=fixed ...` |

- **Before each repair**, copy the SDRF the last entry recorded (`cp <PXD>.sdrf.tsv <scratch>/before.sdrf.tsv`).
  `--diff-from` then fills in the changed columns, the number of changed cells and the changed runs.
- `--review-report` copies the verdict, the reviewer's independence and each finding (severity,
  category, location, resolution `open`). The report's `artifact_sha256` must be the current digest:
  record the review before you change anything.
- `--addresses ENTRY:FINDING=RESOLUTION` says what the repair did with each finding of an earlier
  review entry. FINDING is the finding's position in that entry (0, 1, ...). Always give RESOLUTION:
  without it the finding counts only as `addressed`, never as fixed. RESOLUTION is `fixed`,
  `set-not-available` (the value became `not available`), `rejected` (you pushed back with
  counter-evidence; say why in `--note`) or `deferred` (listed under the manifest's `limitations`).
  A blocker or important finding that no later entry addresses stays open, and
  `provenance check --require-review` fails on it.
- Updating a published file: create the record with `--base-sdrf <published copy>` on the first
  append, or start from the published record (copy it next to the SDRF and keep appending).
- `append` writes nothing and exits 2 when the entry would break the record, for example a review
  appended after the SDRF changed without a revise entry. Fix the cause; do not edit the record.

## Before Step 10

```bash
sdrf-tools provenance check <PXD>.sdrf.tsv --require-review
# updating a published file: pass the same base as the first append
sdrf-tools provenance check <PXD>.sdrf.tsv --require-review --base-sdrf <published copy> [--base-record <published record>]
```

It passes when the last entry matches the file, the chain is unbroken, an independent PASS review
covers the final content, and no blocker or important finding is open. In the
**External reviewer** hand-off, append the `annotate` entry and stop: the caller appends the review
entries.
