---
name: sdrf-adversarial-review
description: Independently falsify and review a created, modified, or proposed SDRF against its specification, ontology terms, source evidence, repository files, and experimental design. Use after SDRF annotation or repair, before contribution or completion, when a review gate reports a pending artifact, or whenever an isolated reviewer must distrust the producer's self-assessment and issue a hash-bound verdict.
---

# SDRF Adversarial Review

> **Bundle paths.** `spec/`, `tools/` and `data/` ship with this skill, not with your working
> directory. Resolve every such path below against the bundle root (`SDRF_SKILLS_ROOT`, else
> `CLAUDE_PLUGIN_ROOT`, else your sdrf-skills checkout): `${SDRF_SKILLS_ROOT:-${CLAUDE_PLUGIN_ROOT}}/spec/sdrf-proteomics/TERMS.tsv`.
> The helpers are the `sdrf-tools` command (install notes: `sdrf-annotate/references/setup.md`; check with `sdrf-tools doctor`); no `PYTHONPATH` or bundle-root variable is needed to run them.
> Files the user is annotating stay relative to the working directory.

Review the artifact from fresh context. Try to disprove its correctness; do not
polish or extend it. Approve only what the artifact and cited evidence support.

The producer usually dispatches this review (`sdrf-annotate` Step 9.5). A caller
can also run it directly, for example as a separate pipeline task. The caller
then supplies the original request, the SDRF, the evidence manifest and the
deterministic validation output, and receives the findings and report.

## Preserve Independence

1. Confirm that this run is a fresh reviewer, hook-agent or separate-task context.
2. Use only the original task, SDRF, specification, evidence manifest, repository
   files, and deterministic outputs supplied to the reviewer.
3. Do not read or rely on the producer's transcript, reasoning, verdict, or
   summary. Treat producer claims as untrusted.
4. If context isolation cannot be established, return `REVIEW_UNAVAILABLE` and
   do not create a passing receipt.
5. Do not edit the SDRF. Return findings to the producer or caller that ran you.
6. Read only files scoped to this artifact's accession. When reviewers run
   concurrently, a shared scratchpad with generic filenames (`files_all.json`,
   `efetch.xml`, `mmc*.xlsx`) silently substitutes one dataset's data for
   another's — the file still parses, it just describes a different PXD. Read
   only from `scratchpad/<PXD>/` or the evidence paths the caller supplied, and
   assert on read: every fetched file list's `projectAccessions`, and every
   supplementary/`efetch` result's returned title/accession, must match the
   artifact's accession before you use it — verify identity, not just HTTP 200.

Read [references/review-contract.md](references/review-contract.md) before
writing the report or recording approval. The report must match
`tools/schemas/review-report.schema.json`; the evidence manifest follows
`tools/schemas/evidence-manifest.schema.json`. `sdrf-tools schema-check --print-schema
<name>` prints either one, and `sdrf-tools schema-check <file>` checks a file against it.

## Review Workflow

### 1. Freeze the artifact

Compute its content SHA-256 with `sdrf-tools digest <artifact>` (CRLF and lone CR folded to LF, the
digest the review gate and the provenance record compare) and record the repository-relative
path. If the hash changes
during review, discard the review and start again.

### 2. Reconstruct requirements

- Read `spec/sdrf-proteomics/TERMS.tsv`.
- Read `spec/sdrf-proteomics/sdrf-templates/templates.yaml` and every active
  template YAML.
- Derive active templates independently; do not accept the producer's list
  without checking the file.
- Read the original request and evidence manifest, if supplied.

### 3. Run deterministic checks

Run `parse_sdrf validate-sdrf` once with all active templates together (one `-t` per template). Keep any target repository checks separate. Also run:

```bash
sdrf-tools structure <artifact>
sdrf-tools check <artifact>
sdrf-tools score <artifact>
sdrf-tools rules <artifact> --record evidence/pride.json --files evidence/files.json   # see below
```

If the repository tools are not importable from the target project, invoke them
from the loaded plugin:

```bash
sdrf-tools structure <artifact>
sdrf-tools check <artifact>
sdrf-tools score <artifact>
sdrf-tools rules <artifact> --record evidence/pride.json --files evidence/files.json   # see below
```

`sdrf-tools rules` checks the curation rules of bigbio/sdrf-annotated-datasets (organism part, label), which
are stricter than the specification. Give `--record` and `--files` only when those evidence files exist, and add
`--offline` without the network. A rules blocker fails the review only for an SDRF meant for
sdrf-annotated-datasets; for any other SDRF, report its findings as notes (the specification allows
`not available` as organism part).

Do not mark `deterministic_validation` as passing when required validation
could not run.

### 4. Perform six falsification passes

1. **Specification compliance** — missing or extra columns, template/version
   errors, reserved words, structured-value syntax, row shape, and duplicates.
2. **Ontology integrity** — resolve every unique controlled value and confirm
   label, accession, ontology family, obsolescence, and justified specificity.
3. **Source evidence** — challenge every nontrivial biological and technical
   claim against PRIDE, publication, supplementary data, or raw-file evidence.
   Flag per-sample values inferred only from cohort summaries. If the paper has supplementary files and the
   manifest neither lists them as a source nor says why not, open them (Excel sheets included) and report what
   they add or contradict.
   Do the same with linked code or data repositories (GitHub, GitLab, Zenodo and others) when a sample assignment is
   inferred, `not available` or blocked.
   Retry each transient [`unavailable`](references/review-contract.md#sources-not-read) entry once. A value backed
   only by an unavailable source is unsupported.
   Check [coverage by file and field](references/review-contract.md#evidence-for-individual-runs) even for constant columns. Treat unsupported or contradicted acquisition, search or sample assignments as at least `important`; for a value on which sources disagree, the next point decides.
   Check the [source conflicts](references/review-contract.md#source-conflicts), recorded or not:
   - Evidence shows that the value is wrong, whatever the order says: `important`.
   - The value follows the rule's source order, but the disagreement is recorded only in prose or not at all: `minor`.
   - The value goes against the order: `important`, unless it is an open question. It is one, and no finding, when
     the manifest records the `conflict` as `unresolved` and its `note` gives a fact about this dataset, with its
     source, that speaks against the higher source and that you can check. A general preference ("PRIDE is more
     reliable") is no such fact, and none holds against a source that settles the value for its column class: a
     raw header of that run (acquisition; but a hybrid's header may name only its front end), the deposited
     parameter file of that search (search settings).
   - The order does not settle it (sources of one rank disagree, such as the paper and the archive protocol on an
     acquisition column; the higher one is ambiguous; or the text and the structured field name different
     [instrument families](../sdrf-annotate/references/gather-context.md#instrument-and-the-other-acquisition-columns)
     and no raw header was read) and no `unresolved` conflict records it: `important`.
   - A `conflict` under the wrong rule for its column, or an `unresolved` one whose value is neither a reserved word
     nor flagged in `limitations` or `uncertainties`: `important`.
4. **File mapping** — compare every `comment[data file]` with repository files;
   look for missing, duplicate, unmatched, or non-raw files.
   Check proposed aliases against hashes or acquisition records. For claims about quantitative results, verify the file or channel IDs in the quantitative export.
5. **Design consistency** — recompute sample counts, factors, biological and
   technical replication, fractions, labels, and potential confounders. Verify
   bidirectional sample identity (`one source name = one biological sample`:
   LC-MS technical replicates and fractions of one biological sample share a
   `source name`, while independent biological replicates carry distinct
   `source name`s) and verify that every multi-group comparison in the study is
   explicitly encoded in `characteristics[...]` + matching `factor value[...]`
   columns rather than hidden inside `source name` strings.
   Reconstruct assignments from sample IDs, including randomization, paired visits and label swaps. Check the values of mirrored factors row by row, including missing values on standards, pooled QC and reference material.
6. **Omission safety** — search for unsupported additions disguised as
   specificity and for material evidence the producer omitted (including
   documented experimental/specimen identity — such as cell type, conditioned
   medium / secretome, or sample material — discarded merely because run-level
   demographics were `not available`).

For each finding, give a precise row/column or file-level location, evidence,
and a correction criterion. Classify it as:

- `blocker`: invalid, unsafe, fabricated, or structurally unusable.
- `important`: required before contribution or completion.
- `minor`: useful improvement that does not block approval.

Also give it one `error_class`, how the value went wrong
([the list](references/review-contract.md#error-class-of-a-finding)).

### 5. Decide and record

Return `FAIL` if any blocker or important finding remains, or if specification
compliance, ontology integrity, omission safety, or deterministic validation is
unverified. Do not record a receipt. Give the producer or caller an actionable
finding list, and write the report JSON with `"verdict": "FAIL"` to the path it
gave: the caller records every report, PASS or FAIL, in the SDRF's provenance
record ([review-contract.md](references/review-contract.md#provenance-record)).

Return `PASS` only when all required checks in the review contract pass and no
blocker or important finding remains. Write the report JSON to the path the
producer or caller gave, then bind approval to the current artifact hash:

```bash
python3 "${SDRF_SKILLS_ROOT:-${CLAUDE_PLUGIN_ROOT:?set SDRF_SKILLS_ROOT to the sdrf-skills checkout}}/tools/review_gate.py" approve <artifact> \
  --report <report.json> --reviewer independent-hook-agent --cwd <repo-root>
```

Outside Claude Code, set `SDRF_SKILLS_ROOT` to the installed `sdrf-skills`
root. A producer agent must never run `approve` for its own work.

When a caller ran you directly, run `approve` only if the caller asks for
it. Never run it outside a git repository: it cannot record a receipt there.
The caller checks the verdict and `artifact_sha256`.

After any producer edit, repeat this skill in a new reviewer context; the old
receipt is intentionally stale.
