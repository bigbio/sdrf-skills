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

## What the numbers do not say

They measure "more complete", not "more correct": a wrong value in a filled cell scores like a right
one. Correctness comes from the independent review (its findings are already in the provenance
record) and, across the corpus, from curated reference SDRFs. Use the metrics to compare versions of
one SDRF and to watch trends, not as a verdict on a dataset.
