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
  environment). Recording it is intended: the record is the dataset's audit trail, and a curator
  needs to know which model produced or reviewed each version. Never guess or infer a model from
  your own behaviour. Add `--effort` only when the runtime states a reasoning-effort setting.
- Leave `--version` out: for an `sdrf-*` agent it defaults to the sdrf-skills bundle version, plus the commit
  when the bundle is a git checkout (`.dirty`: `skills/` has uncommitted changes), which records the skill text
  that produced the change.
- Pass `--model unknown` only when you cannot or may not give the ID, and say why in `--note`,
  starting with `model unknown:`, for example `--note "model unknown: the runtime does not report
  it"`. If your environment's own instructions forbid model identifiers in files that are committed
  or pushed, follow them: pass `unknown` with `--note "model unknown: not allowed in committed files
  here"`. On a `revise` entry, put it after the description of the change.
- For a review, the actor is the reviewer: `--actor-name sdrf-adversarial-review --role reviewer`, and
  `--model` is the model the reviewer context ran on if the dispatch reports it. Otherwise pass
  `unknown` with `--note "model unknown: the reviewer did not report it"`.

## When to append

The moments follow SKILL.md Step 9.5:

| moment | command |
|---|---|
| item 2: the evidence manifest passes its checks; before tracking and the first dispatch | `sdrf-tools provenance append <PXD>.sdrf.tsv --step annotate <actor>` |
| item 4: each reviewer report arrives, PASS or FAIL, before anything changes | `sdrf-tools provenance append <PXD>.sdrf.tsv --step review <reviewer actor> --review-report <report.json>` |
| item 5: each repair, after the rebuild, Step 9 and the manifest update; before the next dispatch | `sdrf-tools provenance append <PXD>.sdrf.tsv --step revise <actor> --diff-from <copy> --addresses 1:0=fixed --reason 'characteristics[age]=finding:1:0+claim:age-1'` (or `--reasons reasons.json`) |

- **Before each repair**, copy the SDRF the last entry recorded (`cp <PXD>.sdrf.tsv <scratch>/before.sdrf.tsv`).
  `--diff-from` then fills in the changed columns, the number of changed cells, the changed runs and
  `changes.values`: each changed value as column, `from`, `to` and cell count (at most 20 per
  column and 100 per entry; the rest are counted in `changes.omitted`).
- **Give a reason for every changed value** (`revise`, `bulk-update` and `manual-edit`). With some
  reasons but not all, `append` exits 2 and lists the values without one; with none at all it
  still writes the entry (so older callers keep working) but warns, and `summary` counts those
  cells as unrecorded. Do not rely on that: `provenance check --require-reasons` (Before Step 10)
  fails a `revise`, `bulk-update` or `manual-edit` of yours that records none, because the reasons are what tie a change to the finding and
  the claim behind it. A reason is `finding:ENTRY:FINDING`, `claim:ID`,
  `rule:ID` or `note:TEXT`, joined with `+` (`note:` takes the rest). Rule of thumb: the finding
  that triggered the change plus the claim that justified the new value, for example
  `--reason 'characteristics[age]=finding:1:0+claim:age-1'`. A finding must also be in
  `--addresses`; a `rejected` finding changes no cell, so it is not a reason. A claim must be an
  `id` in the evidence manifest: give the claim an `id` when you write it. `--reason COLUMN=SPEC`
  covers a column (repeat it per column), `--reason-default SPEC` every value without its own
  reason, and `--reasons FILE` gives reasons per value: a JSON list of `{column, from?, to?,
  reason}`, where (column, from, to) beats (column, to), which beats the column alone. The same
  `append` command with `--reasons-template` prints the changed values as such a file, with empty
  reasons, and writes nothing: fill in the reasons, delete the items `--reason-default` covers,
  and pass it with `--reasons`. A reason that matches no changed value is refused (a typo, or a
  stale file).
- `--review-report` copies the verdict, the reviewer's independence, the report file's digest and
  each finding's severity, category, `error_class` and location (resolution `open`); not its message or
  evidence. The first `error_class` raises the record to `schema_version` 4.
  The report's `artifact_sha256` must be the current digest: record the review before you change
  anything.
- `--addresses ENTRY:FINDING=RESOLUTION` says what the repair did with each finding of an earlier
  review entry. FINDING is the finding's position in that entry (0, 1, ...). Always give RESOLUTION:
  without it the finding counts only as `addressed`, never as fixed (`append` warns), and only
  `fixed` and `set-not-available` findings count as confirmed errors. RESOLUTION is `fixed`,
  `set-not-available` (the value became `not available`), `rejected` (you pushed back with
  counter-evidence; say why in `--note`) or `deferred` (listed under the manifest's `limitations`).
  A blocker or important finding that no later entry addresses stays open, and
  `provenance check --require-review` fails on it.
- A repair that leaves the SDRF unchanged (every finding `rejected`, or only the manifest changed)
  cannot be a `revise`: `append` refuses a changing step when nothing changed. Record it as
  `--step annotate` with the same `--addresses` and a `--note`.
- `append` never updates the evidence manifest after a `revise`. If the manifest has
  `artifact_sha256` (required once a claim has `scope`), set it after each rebuild to what
  `sdrf-tools digest <PXD>.sdrf.tsv` prints; a stale one fails `provenance check --require-review`.
- A record that already exists is continued: after an external FAIL, or in a later campaign round,
  append `revise` (addressing the caller's `review` entry), never a second record. A round you
  discard must leave the SDRF at the digest of the record's last entry.
- Updating a published file: create the record with `--base-sdrf <published copy>` on the first
  append, or start from the published record (copy it next to the SDRF and keep appending).
- `append` writes nothing and exits 2 when the entry would break the record, for example a review
  appended after the SDRF changed without a revise entry. Fix the cause; do not edit the record.
- `sdrf-tools provenance summary <record> [--trail]` shows the decision trail: the changed cells
  grouped by reason (finding with its category, severity and resolution; claim with its sources),
  and with `--trail` every changed value with its entry and reason.
- `sdrf-tools provenance errors <dir> [--model TEXT] [--min-files N] [--json]` says which model makes which
  errors over many records. Per producing model it counts the files with an error: a finding on the SDRF
  was fixed (or an entry that addresses it changed a column it names), or a `revise` or `manual-edit`
  changed a value. The error belongs to the last entry that wrote the column.
  - `repaired before a PASS` is the draft, caught by the process. `corrected after a PASS` is a lower bound
    of what got through: only a file somebody looked at again can show an error, so read it against that
    number ("0 of 0" means nobody checked again, not that the files are clean). PASS means the review, not
    the publication.
  - Not errors: a `bulk-update`, findings on the manifest or record, and findings an entry only lists
    under `addresses`.
  - Compare two models only under the same reviewer: a model whose files only a format gate checked looks
    clean because nobody read the content. One maintainer decision applied to many files counts in each.
  - The numbers are as good as the entries: give `--model`, an `error_class` per finding and the outcome
    (`--addresses 1:0=fixed`), and list the findings of a FAIL.

## QC metrics on each entry

Attach the QC metrics ([qc.md](qc.md)) of the SDRF as it is after the step to every entry you append,
so the record holds a series:

```bash
sdrf-tools qc <PXD>.sdrf.tsv --json -o <scratch>/qc.json     # after the step, before append
sdrf-tools provenance append <PXD>.sdrf.tsv --step revise ... --qc <scratch>/qc.json
```

- Run `qc` on the SDRF and evidence manifest exactly as the entry will record them: `append` refuses
  a report whose `artifact_sha256` is not the SDRF's digest (run `qc` again after any change). Keep
  the report out of the dataset folder; the entry stores its values, and `qc` recomputes them from
  the SDRF in git history.
- The block keeps the digest of the manifest `qc` read (`qc.evidence_sha256`). `append` itself may
  rewrite the manifest afterwards: a `manual-edit` or `bulk-update` moves its `artifact_sha256` (the
  claims, and so the evidence metrics, stay the same), and a person's first correction writes a
  minimal manifest, so a report made before that `append` has null evidence metrics. `qc` warns when
  the manifest's `artifact_sha256` names another SDRF version (`describes_artifact: false`).
- The entry gets a `qc` block (`metric_version`, the templates scored, each metric's value, the
  report's digest) and the record at least `schema_version` 3; records and entries without `qc` stay valid.
  Never write or edit the block by hand.
- `sdrf-tools provenance summary <record>` prints the series, one line per entry with a `qc` block.
  Over several records it also aggregates the last `qc` block of each record (`qc_final`), per
  `metric_version` and observation (qc context and templates), by producing model, producer version
  and month; see [qc.md](qc.md).
- `--qc` is optional: a step with no report is recorded as before.

## Before Step 10

```bash
sdrf-tools provenance check <PXD>.sdrf.tsv --require-review --require-reasons
# updating a published file: pass the same base as the first append
sdrf-tools provenance check <PXD>.sdrf.tsv --require-review --require-reasons --base-sdrf <published copy> [--base-record <published record>]
# optional: compare the last repair's recorded values with the real diff
sdrf-tools provenance check <PXD>.sdrf.tsv --diff-from <copy before that repair>
```

It passes when the last entry matches the file, the chain is unbroken, an independent PASS review
covers the final content, no blocker or important finding is open, and the evidence manifest (when
present) is valid and, if it has `artifact_sha256`, bound to the final content. Entries after
that review must leave the SDRF at the reviewed digest (a no-change `annotate` entry does), except
stamp entries and a person's `manual-edit` entries; a later FAIL review withdraws the PASS. With
the base, an update that adds only stamp or such `manual-edit` entries to the published file needs
no review entry (see below). Your own changes always need a
new review. It must pass before Step 10 reports a passed gate; with `REVIEW_FAILED` or
`REVIEW_PENDING_EXTERNAL` it fails by design. In the **External reviewer** hand-off, append the
`annotate` (or `revise`) entry and stop: the caller appends the review entries.

## Correcting a published dataset

A person can correct a published SDRF later, for example after feedback from the original authors.
Copy the published files, edit the SDRF, append one entry, check:

```bash
F=datasets/<PXD>/<PXD>.sdrf.tsv R="${F%.sdrf.tsv}.provenance.json"
git show upstream/main:"$F" > /tmp/published.sdrf.tsv
# ... edit the SDRF ...
sdrf-tools provenance append "$F" --step manual-edit --actor-kind human --actor-name <name> \
  --role maintainer --diff-from /tmp/published.sdrf.tsv --note "<what changed and why>; see the PR description" \
  [--reason 'characteristics[age]=note:ages from the authors, Table S1']
git add "$F" "$R" "${F%.sdrf.tsv}.evidence.json"   # append may have created both sidecars
git show upstream/main:"$R" > /tmp/published.provenance.json 2>/dev/null  # empty if main has no record
sdrf-tools provenance check "$F" --evidence "${F%.sdrf.tsv}.evidence.json" --require-review \
  --base-sdrf /tmp/published.sdrf.tsv --base-record /tmp/published.provenance.json
```

- `append` moves `artifact_sha256` in the evidence manifest to the new digest (`--keep-evidence-digest`
  turns this off). A dataset with no sidecars yet: the same command starts the record from
  `--diff-from` and writes a minimal evidence manifest (source: the PR description; one claim per
  changed column, quoting `--note`, with ids `correction-1`, ...). No review entry is needed: the
  maintainer who approves the pull request reviews it. Explain in the PR description where the
  information comes from.
- The changed values need no `--reason`: by default their reason is `--note` (and, with a minimal
  manifest, the claim for their column). Add `--reason COLUMN=SPEC` when columns changed for
  different reasons.
- `provenance check` and `provenance summary` report that a person's edit no review entry covers is
  in the final content, never that the content was independently reviewed.
- Edited again after `append`? Restore the sidecars (`git checkout upstream/main -- <record> <evidence>`;
  delete them if main has none) and run the same `append` again: one entry for all your edits.
- Another PR changed the same dataset first: merge (or rebase onto) main, take main's sidecars
  (`git checkout upstream/main -- <record> <evidence>`, at every stop of a rebase), re-apply your SDRF
  edit, fetch the new published SDRF and record, and append and check again as above. Never merge
  the JSON by hand.
- This is for people only: use `--actor-kind human` only when a person edited the file. If you, an
  agent, made the edit, even at a person's request or with information they gave you, record it with
  `--actor-kind agent`; it needs a review entry, like a revise or bulk-update.
