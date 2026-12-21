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
covers the final content, and no blocker or important finding is open. Only stamp entries and a
person's `manual-edit` entries may follow that review; with the base, an update that adds only such
entries to the published file needs no review entry (see below). Your own changes always need a
new review. In the **External reviewer** hand-off, append the `annotate` entry and stop: the caller
appends the review entries.

## Correcting a published dataset

A person can correct a published SDRF later, for example after feedback from the original authors.
Edit the SDRF, then append one entry:

```bash
sdrf-tools provenance append <PXD>.sdrf.tsv --step manual-edit --actor-kind human --actor-name <name> \
  --role maintainer --diff-from <published SDRF> --note "<what changed and why>; see the PR description"
# check it as CI does, with the published files as the base
sdrf-tools provenance check <PXD>.sdrf.tsv --evidence <PXD>.evidence.json --require-review \
  --base-sdrf <published SDRF> [--base-record <published record>]
```

- `append` also moves `artifact_sha256` in `<PXD>.evidence.json` to the new digest, when it described
  the version you edited (`--keep-evidence-digest` turns this off). The sources and claims stay as
  they are: no new evidence source is required.
- No review entry is needed for a person's correction: the maintainer who approves the pull request
  reviews it. Explain in the PR description where the information comes from.
- `provenance check` and `provenance summary` report that a person's edit no review entry covers is
  in the final content, never that the content was independently reviewed.
- A dataset with no sidecars yet: the first append also needs `--base-sdrf <published SDRF>`, and
  you write `<PXD>.evidence.json` once, before it, with `artifact_sha256` set to
  `sdrf-tools digest <published SDRF>`, one source (for example the PR description, or the
  repository record) and one claim for the value you corrected. The append then moves the digest.
- This is for people only: use `--actor-kind human` only when a person edited the file. If you, an
  agent, made the edit, even at a person's request or with information they gave you, record it with
  `--actor-kind agent`; it needs a review entry, like a revise or bulk-update.
