# Adversarial Review Contract

Use one JSON report per SDRF. Store temporary reports outside the worktree when
possible; the gate copies the passing report into git-local state.

The JSON Schemas in `tools/schemas/` (bundle root) define both files; this page
explains them. Where the two disagree, the schema is right. Check a file before
you hand it on:

```bash
sdrf-tools schema-check --schema evidence-manifest <PXD>.evidence.json   # also: every source_ids entry is in sources[].id
sdrf-tools schema-check --schema review-report <report.json>   # the review report
```

`sdrf-tools schema-check --print-schema evidence-manifest` (or `review-report`)
prints a schema when the bundle directory is not at hand.

## Evidence manifest

Schema: `tools/schemas/evidence-manifest.schema.json`. The producer writes it
next to the SDRF as `<PXD>.evidence.json`.

```json
{
  "schema_version": 1,
  "artifact": "path/PXD000001.sdrf.tsv",
  "dataset": "PXD000001",
  "sources": [
    {"id": "pride", "kind": "repository", "location": "https://..."},
    {"id": "paper", "kind": "publication", "location": "PMC..."}
  ],
  "claims": [
    {
      "location": "characteristics[organism] rows 1-12",
      "value": "Homo sapiens",
      "source_ids": ["pride", "paper"],
      "evidence": "Exact organism in project record and Methods"
    }
  ],
  "limitations": ["No sample-level age table was available"]
}
```

The manifest is provenance, not proof. Re-open cited sources and check that
they support the stated granularity.

### Source conflicts

A claim whose sources disagree carries a `conflict`: what each source said (`observations`), the value
taken (`chosen`), the values not taken (`rejected`), the precedence `rule` that decided it and a `status`
(`resolved` or `unresolved`). The top-level `uncertainties` list (`column`, `reason`, `candidate_sources`)
names columns a person should settle. Rule ids, the precedence behind them and an example:
[gather-context.md §1.6](../../sdrf-annotate/references/gather-context.md#16-record-every-disagreement-between-sources-as-a-conflict).

- **Reviewer.** `sdrf-tools schema-check <PXD>.evidence.json` prints a summary line (`conflicts: N (M unresolved: 'column', ...); uncertainties: K`) and a warning for each unknown rule or unflagged unresolved conflict. When claims list per-source `observations`, a second line counts them (`observations: N claim(s), E entries; D claim(s) with differing values and no conflict`). Each of the D claims gets a warning, as do repeated entries and a claim that has both `observations` and a `conflict`. Observation values are the sources' own words; nothing checks them against the claim's `value`, so compare them by eye. Re-open the sources of every conflict and check the observations and the order the rule gives; look for disagreements the manifest records only in prose or not at all. Severities: SKILL.md, pass 3.

### Sources not read

The optional `unavailable` list names sources the producer tried and could not read, each with a `reason`
(schema: `tools/schemas/evidence-manifest.schema.json`). `schema-check` prints a count line (`unavailable: N source(s); T transient, P permanent, U unknown`) when there are any.

- **Reviewer.** A transient entry (rate limit, server error, timeout, offline) may read now: try it once, and if it
  gives a value, check the claim against it. A value the manifest rests on a source listed only under `unavailable` is
  unsupported. A gap that weakens a value needs a `limitations` sentence too. Severities: SKILL.md, pass 3.

### Evidence for individual runs

`manifest-coverage` checks whether a claim names a column. A single claim can cover the column while its source supports only two of 36 files.

- **Producer.** In the existing claims or a cited table, map each reported acquisition or search setting to the affected `comment[data file]` names, value and source. A documented file-to-method or file-to-search mapping can support a group. Record gaps in `limitations`. A claim's optional `scope` (its column plus `all_rows` or a list of `runs`) states the same mapping so that `sdrf-tools manifest-scope` can check it cell by cell ([validation.md](../../sdrf-annotate/references/validation.md#evidence-scope-optional)).
- **Reviewer.** Join the final SDRF to the primary evidence by filename. Check each distinct file and value, including values repeated across the entire column. Count one acquisition once across multiplexed rows and flag inconsistent acquisition values between channels. Check channel assignments separately. If the manifest has scoped claims, `manifest-scope` output shows which cells a claim reaches and whether the value matches; it does not show that the source supports the value.
- **Report.** In `checks.source_evidence.evidence`, give counts of supported, contradicted and unverified files per claimed field. Identify disagreements and gaps by filename or cite the table listing them. A documented gap in an optional field can be acceptable when the SDRF makes no claim.

Use acquisition timestamps for dates and the active method or scan records for settings. A filename prefix or search import time cannot establish acquisition day. Check stepped energies, isolation width and analyzer settings for overrides. For search tolerances and fixed or variable modifications, check the deposited configuration or parameter export for that search. Observed mass errors and modification hits alone cannot establish its settings.

Check the experiment template before interpreting modifications. For `top-down`, verify known or expected sample modifications. For `targeted-proteomics`, distinguish the heavy labels of standards from labels applied to study samples.

## Passing report

Schema: `tools/schemas/review-report.schema.json`. `review-gate approve` also
checks that `artifact` and `artifact_sha256` name the file on disk.

Optional: `confidence` (0 to 1, when the caller asks) and `coverage` (copied from
`sdrf-tools audit-existing --json`).

```json
{
  "schema_version": 1,
  "artifact": "path/PXD000001.sdrf.tsv",
  "artifact_sha256": "sha256-of-the-content-you-reviewed",
  "verdict": "PASS",
  "summary": "Independent review found no blocking or important issues.",
  "reviewer_context": {
    "independent": true,
    "context": "fresh hook agent without producer transcript"
  },
  "evidence_manifest": "path/PXD000001.evidence.json",
  "checks": {
    "spec_compliance": {"status": "pass", "evidence": "Template validator passed ..."},
    "ontology_integrity": {"status": "pass", "evidence": "Unique controlled terms resolved ..."},
    "source_evidence": {"status": "pass", "evidence": "Claims checked against ..."},
    "file_mapping": {"status": "pass", "evidence": "All 24 raw files matched ..."},
    "design_consistency": {"status": "pass", "evidence": "Counts and factors recomputed ..."},
    "omission_safety": {"status": "pass", "evidence": "Every value traced to a cited source ..."},
    "deterministic_validation": {"status": "pass", "evidence": "Commands and exit codes ..."}
  },
  "findings": [
    {
      "severity": "minor",
      "category": "organism_part",
      "error_class": "term-granularity",
      "location": "characteristics[organism part] rows 1-24",
      "message": "'lung' is right but coarser than the paper.",
      "evidence": "Methods, Samples: 'left lower lobe of the lung'."
    }
  ]
}
```

`artifact_sha256` is required and must be the hash you froze in step 1 of the
review, not a hash recomputed at approval time. The gate rejects the report when
it does not match the artifact on disk: that mismatch means the content changed
after you read it, so the review no longer describes what would be approved.

Allowed finding severities are `blocker`, `important`, and `minor`. A passing
report may contain minor findings only. A failing report uses the same schema
with `"verdict": "FAIL"`, status `fail` on each check that failed or could not
run, and every blocking finding listed, and is written to the caller's path like
a passing one; the gate never accepts it. Every required check needs concrete
evidence; `source_evidence`, `file_mapping`, and `design_consistency` may use
`not_applicable` with an explanation. Specification compliance, ontology
integrity, omission safety, and deterministic validation must pass.

`omission_safety` has no `not_applicable` status: an SDRF can always be checked
for values that assert more than the cited evidence supports. If you could not
perform that pass, the verdict is `FAIL`, not a passing report with the check
left out.

### Error class of a finding

Give every finding one `error_class`: how the value went wrong. `category` says what the finding is about,
`severity` how much it matters. Take the first class below that fits; two separate mistakes are two findings.

| `error_class` | the finding is that |
|---|---|
| `record` | the SDRF value stands; the evidence manifest or provenance record is wrong or incomplete (a disagreement recorded nowhere, a claim that cites the wrong source) |
| `sample-mapping` | a sample, run, file or channel belongs to another sample or preparation, or a sample has no name of its own (`run_0005`, two samples under one name, one sample under two) |
| `design-structure` | replicate, fraction, pooling or factor structure does not describe the experiment, or rows of a multiplex are missing |
| `spec-format` | the content is right but its form or place is wrong: `NT=/AC=` encoding, two terms in one cell, a value in the wrong column (one finding, not also an `omission` where it belongs), `not available` against `not applicable`, a missing column whose right content is a reserved word or fixed by the template |
| `wrong-accession` | label and accession name different terms (UNIMOD:1 against UNIMOD:21) |
| `term-granularity` | the concept is right but coarser or finer than the evidence supports |
| `omission` | a source gives the value, and it stands nowhere in the SDRF: a reserved word, an empty cell or no column |
| `weaker-source` | the value comes from a source that a better one contradicts, or a fact about this dataset refutes, and it is no open question (SKILL.md, pass 3); a missing `conflict` entry is part of this finding |
| `source-misread` | the source the value rests on gives another value |
| `unsupported-value` | no source gives the value (a cited one that is silent included), or you cannot name the one it rests on: invented, defaulted, or inferred without saying so |
| `other` | none of these; say in `message` what it is |

The source order is a rule for deciding, not proof of which source is right. A value that goes against it for a
checkable reason is an open question, which the manifest records as an `unresolved` conflict; it is not an error and
gets no finding.

The class says what you found, not that the finding was right. Only a later entry's resolution says that: a finding is
a confirmed error once it is `fixed` or `set-not-available`; `rejected` means it was none. Minor findings that no later
entry addresses stay `open` and count as neither. `schema-check` warns on a finding without a class.

## Provenance record

The caller, not the reviewer, records each review in the SDRF's provenance record
(`<PXD>.provenance.json`) with `sdrf-tools provenance append --step review
--review-report <report.json>`, PASS or FAIL, so write the report JSON for either
verdict. The entry takes `verdict`, `reviewer_context.independent`, the report
file's digest, and each finding's `severity`, `category`, `error_class` and `location` (resolution
`open`); `message` and `evidence` stay in the report. The report's
`artifact_sha256` must still be the SDRF's digest when the entry is appended, so
the caller records the review before the SDRF changes; later entries record how
each finding was resolved. Give each finding a `location` precise enough to find
again (column and rows, or the data files), and write `category` as a short,
stable slug (`sample_assignment`, `file_mapping`, `acquisition`, `search_settings`,
`organism`, ...): `sdrf-tools provenance summary` counts findings by it and by `error_class`.

On a re-review, the repair's `revise` entry lists each changed value with its
reason (`sdrf-tools provenance summary <record> --trail`). When a change cites a
claim that does not support the new value, that is a finding, like any other
value the evidence does not support.
