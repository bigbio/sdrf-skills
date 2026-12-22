# Reference: validating an SDRF (review mode and Step 9 of sdrf-annotate)

## The command

```bash
parse_sdrf validate-sdrf -s <file.sdrf.tsv> -t <template1> [-t <template2> ...] [--use_ols_cache_only]
```

Several `-t` flags validate against their union. Add `--use_ols_cache_only` when offline;
`--skip-ontology` only for a fast structural pass. Collect every ERROR and WARNING.

## Will quantms read it?

```bash
cd "$(mktemp -d)" && parse_sdrf convert-openms -s <file.sdrf.tsv> -t2   # writes openms.tsv here
```

`validate-sdrf` checks the format; the conversion quantms runs before reprocessing is stricter,
and two failures pass validation and the repository CI alike:

- **One technical replicate per data file.** All rows of one run - the SILAC/TMT channels
  injected together - carry the same `comment[technical replicate]`. A shared reference or
  control measured in several runs gets one source name per run, not a replicate counter.
  `sdrf-tools structure` reports this as `technical-replicate-varies-within-file`.
- **Readable tolerances.** `comment[precursor mass tolerance]` = `not available` is legal SDRF,
  but the converter stops on it. Before settling for the sentinel, look for the value in the
  deposited search output (`sdrf-tools search-params` on `mqpar.xml`, `summary.txt`,
  `parameters.txt` or `combined/andromeda/*.apar`); if it is truly unrecorded, keep the sentinel
  and say in the report that the file cannot be converted as is.

## Step 0.5: Protect the Machine During Validation

Validation can be expensive because `parse_sdrf` may trigger ontology lookups,
template loading, and large file parsing. **Measured cost**: a single
`parse_sdrf validate-sdrf` run with full ontology validation peaks at **~1.9GB
RSS** (each `-t` template loads its own ontology data into memory). On a
16GB-class laptop, `xargs -P 16` (or any double-digit concurrency) demands
30GB+ of RAM and *will* thrash swap and hang the machine — this has caused
multiple full-machine restarts in practice. Do not guess at a safe
concurrency; measure it:

```bash
# Before any batch validation over more than ~10 files, check headroom:
sysctl hw.memsize                 # total RAM (macOS)
vm_stat | head -5                 # free pages (macOS); `free -h` on Linux
df -h / 2>&1                      # free disk — swap needs room too
```

Use these resource guards:

- Default to serial validation for autonomous loops unless there is a clear reason to parallelize
- If validating multiple SDRFs in parallel with full ontology checks, keep concurrency small: at most `2` `parse_sdrf` jobs at a time (≈3.8GB peak — leave the rest of RAM for the OS, IDE, browser)
- **Two-pass strategy for large batches (tens to thousands of files)**: first run every file with `--skip-ontology` (≈130MB RSS, ~15x lighter — safe at concurrency 8-16) to catch structural/required-column errors fast and cheap; fix those; only then run the full ontology pass, and only at concurrency ≤2. If the files will be validated by CI anyway (a repo's GitHub Actions workflow), consider skipping the local full-ontology pass entirely — push after the cheap structural pass and read the CI logs for the authoritative ontology-level result instead of reproducing that cost locally.
- If `techsdrf`, raw-file conversion, or other heavy IO/CPU work is running, validate only `1` SDRF at a time
- Validate changed datasets first, not the whole collection by default
- Prefer batch manifests or representative smoke checks before full-sandbox sweeps
- For large SDRFs, validate unique values once rather than re-checking repeated ontology terms row by row

If the machine looks stressed or validation becomes unresponsive, reduce concurrency before continuing. If disk free space is under ~10-20GB, treat any large download or batch-write operation (dataset downloads, raw-file conversion, bulk SDRF generation) as high-risk until space is freed — low disk space also constrains how much the OS can grow swap, which turns a memory spike into a full hang instead of graceful slowdown.

## Structural and consistency checks

Run the deterministic structural checks first — they decide from the file alone, so do not
re-reason about what they cover:

```bash
sdrf-tools structure <file.sdrf.tsv>
```

Exit 0 means clean; exit 1 lists one line per violated invariant. It catches things `parse_sdrf`
validates as correct: DDA and DIA rows in the same file, a `comment[sdrf template]` value that
changes from row to row, several templates packed into one cell instead of repeated columns, a
declared `dia-acquisition` template contradicted by a DDA acquisition value, factor value columns
that are not last, `not available` / `not applicable` in a column whose TERMS.tsv row forbids it
(omit the column instead), and the row-coordinate rules: technical replicates numbered 1..n within
a sample, a sample having as many data files as it claims replicates, and
(`source name`, biological replicate, technical replicate, fraction identifier, label) unique across rows.
It also flags `characteristics[...]` values written as an `NT=<label>;AC=<accession>` pair: a sample
property is the bare label (`colon`), or the identifier alone where the column is an accession
(`CVCL_0030`). The NT/AC form belongs to `comment[...]`. Structured sample properties keep their own
keys (`SN=` pooled sample, `CT=`/`QY=` spiked compound) and are not affected.
Fix every line it reports before working through the list below.

- [ ] All rows have the same number of columns (no ragged rows)
- [ ] Uniqueness: (`source name` + `assay name` + `comment[label]`) is unique (ERROR); (`source name` + `assay name`) unique (WARN); coordinate (`source name`, `characteristics[biological replicate]`, `comment[technical replicate]`, `comment[fraction identifier]`, `comment[label]`) unique across rows — no duplicate coordinates
- [ ] Value encoding by column type: `characteristics[...]` ontology values are the BARE label (flag a pure `NT=;AC=` pair); `comment[...]` CV values are `NT=<label>;AC=<accession>`; structured characteristics (`spiked compound` CT=/QY=, `pooled sample` SN=) keep key-value
- [ ] `comment[proteomics data acquisition method]` resolves to a descendant of `PRIDE:0000659`; reject `MS:1000206`/`MS:1003221`/`NCIT:C161786` and any `comment[dia method]` column
- [ ] NT/AC agreement: for each `NT=…;AC=…`, the accession's OLS label matches NT= (catches label/accession swaps beyond UNIMOD)
- [ ] `source name` values follow a consistent naming pattern
- [ ] `characteristics[biological replicate]` values are sequential integers
- [ ] `comment[fraction identifier]` values are consistent across samples
- [ ] Mirrored factors match their source columns row by row, including `not applicable` versus `not available` for QC and reference rows
- [ ] If TMT: correct number of rows per raw file (6 for TMT6, 10 for TMT10, 11 for TMT11, 16 for TMT16)
- [ ] If SILAC: 2-3 rows per raw file (light/medium/heavy)
- [ ] File names in `comment[data file]` are unique per assay name
- [ ] `technology type` is the same across all rows
- [ ] Inspect repeated columns by position and check their multiplicity against the active contract. Declare each template once.
- [ ] `comment[modification parameters]` follows the [active template's meaning](technical-values.md) (§5.2). Check differences between runs against the applicable search settings, sample evidence or spike-in panel.
- [ ] `comment[instrument]` should be consistent (or documented if multiple instruments used)
- [ ] `characteristics[sampling time]` uses the template pattern `number + unit` such as `0 day`, `8 day`, or `12 week` when time-course metadata is present
- [ ] `characteristics[depletion]` uses the controlled values `depletion` or `no depletion` rather than local variants like `depleted` or `yes`

## Evidence scope (optional)

`manifest-coverage` (SKILL.md Step 9.5) asks only whether some claim names a column, so one claim
about one RAW file can cover a column of 36 runs. A claim may carry a `scope`: one `column`, then
`all_rows` with `expected_rows`, or `runs` (each a `data_file`, narrowed by `label`, `all_labels` or
`assay_name`), an optional `analysis` declared in `analyses[]` (one search branch), and a `basis`
(`direct` or `inferred`). A scoped claim needs an `id`, and the manifest an `artifact_sha256` (what
`sdrf-tools digest <file.sdrf.tsv>` prints) that binds the claims to one version of the SDRF.

Run the check when the manifest has scoped claims, typically for acquisition and search settings
recorded as [evidence for individual runs](../../sdrf-adversarial-review/references/review-contract.md#evidence-for-individual-runs):

```bash
sdrf-tools manifest-scope <file.sdrf.tsv> <PXD>.evidence.json [--json]
```

Each cell gets one state, highest first:

| state | meaning |
|---|---|
| `conflict` | two unqualified claims, or two claims of one analysis, give the cell different values |
| `mismatch` | a claim reaches the cell with another value (compared as written: `23% NCE` is not `23 NCE`) |
| `claimed` | an unqualified `direct` claim matches |
| `inferred` | only unqualified `inferred` claims match |
| `context_only` | only claims tied to an `analysis` match |
| `text_only` | no scoped claim reaches the cell, but a claim without scope names the column |
| `unclaimed` | no scoped claim reaches the cell and no claim without scope names the column |

It also reports `stale` (`artifact_sha256` is not the SDRF's digest; no cell counts),
`unresolved`, `unmatched` and `ambiguous` (a claim or selector that reaches no row, or several
where one was meant), `mixed_analyses` (no single analysis supports a row's settings) and
`acquisition_conflict` (rows of one data file disagree on an acquisition setting). Exit 0: no problem (`inferred`, `context_only`,
`text_only` and `unclaimed` are counted, not failed); 1: a stale binding, `conflict`, `mismatch` or
another problem; 2: unreadable input or an invalid manifest. Run-key columns (`comment[data file]`,
`comment[file uri]`, `comment[label]`) get no state: check them with `sdrf-tools audit-existing --runs`.

The check is opt-in: Step 9.5 runs it when any claim has `scope`. `review-gate gate` and
`provenance check` (which dataset pull requests must pass) never run it; `schema-check` and `provenance check` validate only the shape of the scope
fields. A `claimed` cell means the claim reaches it with the same value, not that the source supports
the value: the reviewer still re-opens the source. After each rebuild, update `artifact_sha256`, or
the check reports `stale` and `provenance check --require-review` fails.

## Reporting

Errors first, then warnings, then the checklist items that failed, each with row and column. Say
what ``sdrf-tools fix` (patterns: `fix-patterns.md`)` can repair deterministically and what needs the record. Do not fix
here. If the file is for a ProteomeXchange dataset and validates clean, the next step is review:
`/sdrf-skills:sdrf-annotate <file.sdrf.tsv>`.
