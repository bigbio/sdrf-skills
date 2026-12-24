# QC metrics (`sdrf-tools qc`)

A fixed set of deterministic metrics for one SDRF, versioned as `metric_version` (`qc/1`). The tool
computes them; never estimate or write them yourself. Stored per provenance entry
(`provenance append --qc`, see [provenance.md](provenance.md)), they show how one dataset changes from
annotate through review and revise to a manual edit, and how a corpus changes by date, model and
skill version.

```bash
sdrf-tools qc <PXD>.sdrf.tsv                                  # human-readable
sdrf-tools qc <PXD>.sdrf.tsv --json -o <scratch>/qc.json      # the report, for provenance append --qc
sdrf-tools qc <PXD>.sdrf.tsv -t ms-proteomics -t human        # override the declared templates
sdrf-tools qc <PXD>.sdrf.tsv --manifest other.evidence.json   # default: <stem>.evidence.json next to the SDRF
sdrf-tools qc <PXD>.sdrf.tsv --ols                            # ontology values against OLS (network)
```

Exit code 0 means the report was computed, whatever its values; 2 means it could not be (missing
file, unknown template, unreadable manifest). The JSON layout is fixed by
`tools/schemas/qc-report.schema.json` (`sdrf-tools schema-check <qc.json>`). Every metric has a
`value`; `null` means it could not be computed (for instance no evidence manifest).

## The metrics

| metric | value |
|---|---|
| `completeness` | the `sdrf-tools completeness` score ([template-completeness.md](template-completeness.md)): `(2*F_req + F_rec)/3`, capped at 0.5 when a required column is absent |
| `completeness.acquisition` | the same formula over instrument, acquisition method, dissociation method, collision energy, MS2 mass analyzer |
| `completeness.phenotype` | the same formula over organism part, disease, cell type, cell line, sex, age, developmental stage, ancestry category (ethnicity), individual |
| `reanalysis.identification` | share of rows with a usable value in every column a re-search needs: organism, instrument, cleavage agent, modification parameters, precursor and fragment mass tolerance, dissociation method, label, fraction identifier, data file |
| `reanalysis.quantification` | share of rows with label, source name, assay name, data file, biological and technical replicate, and a value in every factor value column (at least one) |
| `validation` | `sdrf-tools check` (in-process) and `parse_sdrf validate-sdrf` (when installed): true when every validator that ran passed, false when one failed, null when none ran or one crashed or timed out; errors and warnings per validator |
| `ontology.valid` | share of ontology values that are well formed (offline): `NT=` and `AC=` both present, `AC` a `PREFIX:ID` from the column's ontologies, a UNIMOD accession with its known label, characteristics as bare labels. With `--ols`: share verified against OLS |
| `design.checks` | true when the row-uniqueness key is unique, every factor value column varies, every run has a source name, and each (data file, label) pair is one row |
| `evidence.coverage` | share of non-sentinel values that an evidence-manifest claim covers (`manifest-coverage` rules) |
| `evidence.primary` | share of claims that cite a primary source kind (not `ontology` or `specification`) and are not `scope.basis: inferred`; a source `kind` outside the fixed list ([gather-context.md](gather-context.md)) counts under `unknown_kind` and lowers the share |
| `reserved.not_available` | share of `not available` cells; `explained_share`: the share of those whose column a manifest `limitations` or `uncertainties` entry names (by header, or by its inner name as whole words; a heuristic) |

Within a class, the class's required columns form `F_req` and its recommended and optional columns
`F_rec`; a class column the templates do not define is listed under `not_in_templates` and not
scored. A usable value is anything but empty, `not available` or a wrong reserved word; `not
applicable` counts. The column classes are defined once, in `tools/qc.py` (`COLUMN_CLASSES`), and
follow the column classes of the source-weighting table in [gather-context.md](gather-context.md).
Changing a class, a rule or a formula gets a new `metric_version`: values of different versions are
not comparable.

`validation` never fails because `parse_sdrf` is missing: it is recorded as `not run`. Without
`--ols`, `parse_sdrf` runs with `--skip-ontology` and nothing goes to the network. With `--ols`,
cell values go to OLS, UNIMOD and, for a cell line OLS lacks, Cellosaurus, as with `sdrf-tools check`.
`parse_sdrf` takes template names only and validates against the release it ships: a pinned
`-t name@version` is listed under `pins_not_honoured`. A `parse_sdrf` run that exits without
reporting an error (a crash) is `error`, not `fail`.

The provenance `qc` block keeps, next to the values, which checks produced them (`context`: the
ontology mode and each validator's status), so a pass with `parse_sdrf` not run is not read as a
full pass. `qc` reads the SDRF and the manifest once into a private copy and computes every metric and
digest from that copy, so an edit while it runs cannot mix two versions; it refuses an `-o` path
that is one of its inputs.

## Survival (`sdrf-tools survival`)

```bash
sdrf-tools survival agent.sdrf.tsv curated.sdrf.tsv          # e.g. git show <rev>:<path> > agent.sdrf.tsv
sdrf-tools survival agent.sdrf.tsv curated.sdrf.tsv --json
```

`survival/1` compares the version an agent left with a later version a curator corrected. `value` is
the share of the agent's values (cells other than empty and `not available`) that the curated
version keeps, surrounding space aside. Case counts: `Liver` to `liver` is a change.

- Columns are matched by name and occurrence, case aside. A renamed header counts every value of the
  column as changed (and its cells in the new column as added).
- Rows are matched by data file and label, as `provenance diff` matches them. With a
  `comment[data file]` column on both sides, reordered rows change nothing. Rows left over on both
  sides are then paired in file order when both sides have the same number left over. So a corrected
  data file name changes one value, not the whole row. Without a data file column on both sides, rows
  are matched by position, and reordering counts as change.
- A value in a row or column the curator removed counts as changed (`removed`). A filled
  `not available` (`not_available_filled`) and a cell the curator added (`cells_added`) are counted
  apart and do not lower the share. `changed_by_column` shows where the curator corrected.

The JSON output is described by `tools/schemas/survival-report.schema.json`. Survival works on one
pair of files. To run it over the datasets repository, feed it pairs, for example from `git show`.
It is not in the qc report: it needs a later version, so it is known only afterwards.

## Over the corpus and the review

`sdrf-tools provenance summary <dir>` reads every record under a directory. Next to the qc series of
each record it reports:

- `qc_final`: the last `qc` block of each record, per `metric_version` and per observation. The
  observation is the block's `context` (ontology mode; for each validator whether it ran, `not run` or
  `error`; pins parse_sdrf did not honour) and its templates. A pass and a fail both count as "ran".
  Blocks without a context are `context not recorded`. Values of different versions or observations
  are never averaged together. For each metric the mean over the records with a value; for
  `validation` and `design.checks` the mean is the share that passed. The same per producing model,
  per producer version (`actor.version`: for an sdrf-* agent the bundle version and commit) and per
  month of the block. Means are per record, unweighted. A record with two producer models counts in
  both groups, so the groups need not add up to the total.
- `findings_by_severity` and `records_per_revise_rounds`, next to the existing verdict, review rounds and
  findings by category and error class.

`ontology.right` and `design.correct` are not computed: they are the reviewer's judgement, and the
summary already counts the review's findings by category, severity and error class. A benchmark set of
curated SDRFs to re-annotate is a choice for the maintainers, not a tool.

## What the numbers do not say

They measure "more complete", not "more correct": a wrong value in a filled cell scores like a right
one. Correctness comes from the independent review (its findings are already in the provenance
record) and, across the corpus, from curated reference SDRFs. Use the metrics to compare versions of
one SDRF and to watch trends, not as a verdict on a dataset.
