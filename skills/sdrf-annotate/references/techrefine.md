# Reference: verifying technical metadata from the raw files (Step 5.6 of sdrf-annotate)

> **Bundle paths.** `spec/`, `tools/` and `data/` ship with this skill, not with your working
> directory. Resolve every such path below against the bundle root (`SDRF_SKILLS_ROOT`, else
> `CLAUDE_PLUGIN_ROOT`, else your sdrf-skills checkout): `${SDRF_SKILLS_ROOT:-${CLAUDE_PLUGIN_ROOT}}/spec/sdrf-proteomics/TERMS.tsv`.
> The helpers are the `sdrf-tools` command (install notes: `setup.md`; check with `sdrf-tools doctor`); no `PYTHONPATH` or bundle-root variable is needed to run them.
> Files the user is annotating stay relative to the working directory.

The raw files are read with **prideQC** ([PRIDE-Archive/prideQC](https://github.com/PRIDE-Archive/prideQC),
PyPI `prideQC`, command `prideqc`). It reads mzML and vendor files with pyOpenMS and reports, per file, what
the run shows: instrument, analyzer and ionization from the file's own CV terms, MS2 dissociation and
collision energy, DDA or DIA, the MS2 resolution regime, measured mass error, and exploratory reporter-ion and
mass-shift evidence. Every value carries a status, and that status decides what may go into the SDRF (Step 5).

Read [headers or run logs](technical-values.md#56-verify-acquisition-values-by-file) first: a bounded header
read (gather-context 1.3d) settles most acquisition values without a download. prideQC is the next step, for
the values a header leaves open.

## Step 1: Prerequisites

### 1.1 prideQC, in its own environment

```bash
prideqc --version
# If missing: install it isolated, never into the sdrf-skills environment
uv tool install prideQC        # or: pipx install prideQC
```

prideQC 0.4 pins `sdrf-pipelines<0.2`. Installed next to sdrf-skills it would replace `parse_sdrf` 2.x, which
validates SDRF 2.0.0 files. Keep it in its own environment, and validate with the `parse_sdrf` of sdrf-skills
(Step 7), never with `prideqc check-sdrf`.

### 1.2 Vendor files

- **Thermo `.raw`**: read natively, through a .NET runtime of the same CPU architecture as Python. When the
  reader reports that .NET was not found, set `DOTNET_ROOT`. When no matching runtime is available, convert to
  mzML and run prideQC on the mzML:
  ```bash
  thermorawfileparser -i run.raw -o mzml/ -f 2      # conda install -c bioconda thermorawfileparser
  ```
- **Bruker `.d` / `.d.zip`**: read natively; a `.d.zip` is extracted to a temporary folder. For the DIA
  isolation windows alone, no download is needed (Bruker section below).
- **SCIEX `.wiff` / `.wiff2`**: convert with `msconvert` (ProteoWizard) first.

prideQC joins its results to the SDRF on the exact file name. When you analyse a converted file
(`run.mzML`), map it back to the deposited name (`run.raw`) in the claim.

In unattended mode (SKILL.md Step 0), install nothing. If prideQC or a needed reader is missing, skip this
workflow and record that under `limitations`.

## Step 2: Choose the mode

In unattended mode, use Mode B when the raw files are already local, Mode A only when the request asks for
raw-file verification, and otherwise skip this workflow and note under `limitations` that technical values
were not verified from raw files.

### Mode A: one file from PRIDE

```bash
prideqc analyze --accession PXD###### --file <exact deposited file name> \
  --download-dir dl/ --output-dir qc/ --no-progress
```

Always name exactly one `--file`, and never pass `--sdrf` to this command: with `--sdrf` and no `--file`,
prideQC downloads every data file the SDRF lists. A whole raw file is the last resort of gather-context 1.3d:
say in the claim why the header did not settle the value. Cover other instrument or method groups with
bounded header reads, never a second whole file; what they leave open goes under `uncertainties`.

### Mode B: local files

```bash
prideqc analyze run01.raw run07.raw run12.raw --output-dir qc/ --workers 3 --no-progress
```

Pick files that cover the fractions, batches and methods of the dataset; three is a good start. Apply a
value only to the files analysed or explicitly mapped to that method. Even a shared method cannot establish
a shared acquisition date.

### Optional switches

- `--estimate-mass-error`: measured precursor and fragment mass error, and a suggested tolerance from it.
- `prideqc raw-evidence <files> --accession PXD###### -o raw-evidence.json`: a compact per-file packet with the
  acquisition method, the MS2 resolution regime and centroid TMT reporter evidence, plus a `qc_packet_hash`
  to cite in the manifest. It adds no dissociation or collision energy; take those from `analyze`.
- `--estimate-mass-shifts`, `--diagnostics`: exploratory modification evidence (Step 5).

## Step 3: Read the results

`analyze` writes `qc/annotations.tsv`, one row per file and field:
`data_file, field, value, evidence, method, support, total, detail`. `evidence` is `observed` (recorded in the
file), `inferred` (a heuristic over the spectra) or `unavailable` (prideQC declines to say).

| field | evidence | SDRF column | use |
|---|---|---|---|
| `instrument` | observed | `comment[instrument]` | the file's instrument CV term(s); one term is the model, several mean a mixed or unclear configuration |
| `dissociation_ms2` | observed | `comment[dissociation method]` | method per MS2 scan count; beam-type CID `MS:1000422` is written `NT=HCD;AC=MS:1000422` |
| `collision_energy_ms2` | observed | `comment[collision energy]` | recorded energies with units; several recorded values do not establish stepped energy within a scan |
| `acquisition_method` (+ `_evidence`) | inferred | `comment[proteomics data acquisition method]` | DDA `PRIDE:0000627` or DIA `PRIDE:0000450`; abstains on sparse or mixed runs |
| `mass_analyzers`, `ionization`, `instrument_serial_numbers` | observed | none | context; they distinguish instruments of one model |
| `suggested_*_search_tolerance_*` | inferred | none | measured precision (with `--estimate-mass-error`), not the search setting |
| `labeling_strategy`, `chromatography_type` | unavailable | none | prideQC does not assign labels or chemistry |
| `ms_level_coverage` | observed | none | which MS levels the run has; MS3 points to an SPS-MS3 design |

`raw-evidence` adds `resolution.regime` (high- or low-resolution MS2) and `tmt_reporter_evidence`, which is
marked `EXPLORATORY_NOT_FOR_AUTOMATIC_SDRF_WRITEBACK`.

## Step 4: Compare with the SDRF

For each technical column, compare the declared value with what each analysed file shows, and list:

- **match**: the file confirms the value;
- **conflict**: the file shows another value;
- **missing**: the file shows a value the SDRF leaves empty or `not available`;
- **more specific**: the file names a narrower term (PRIDE says "Q Exactive", the file says "Q Exactive HF-X").

Give each conflict and missing value the evidence for accepting or rejecting it.

## Step 5: Apply

- **Observed** values may fill empty or `not available` cells of the files analysed, and may replace a
  generic instrument with the specific model the file records. Any other conflict with the record or the
  paper: keep the declared value, record the conflict under `limitations`, and say which source the reviewer
  should trust.
- **Inferred** acquisition method may fill an empty cell only when the record or the paper does not
  contradict it; otherwise it goes under `uncertainties`.
- **Measured mass error and suggested tolerances** never replace the configured search tolerances. Use them
  only to question an implausible one ([technical values, §5.2.1](technical-values.md)).
- **Exploratory evidence** (TMT reporter ions, labeling candidates, mass shifts, diagnostic ions) never sets a
  label, a channel or a modification on its own. A search can allow a modification with no observed hits,
  and a reporter ion can come from a labelled standard; resolve it against the sample and channel map and
  the deposited search ([technical values, §5.2](technical-values.md)).

Write accepted file-specific values into `runs.tsv`. Use `technical.tsv` only for values supported across
every affected file. Cite each value in the manifest as a `raw-file` source: the deposited file name, the
prideQC version (`prideqc --version`), the field and its evidence status, and for `raw-evidence` the
`qc_packet_hash`. Rebuild, validate and repeat independent review (SKILL.md Steps 6, 9 and 9.5).

In interactive mode, show each proposed change with the files it covers and let the user accept or reject it:
```text
For S1_IP_1.raw:
  comment[instrument]: "Q Exactive" -> NT=Q Exactive HF-X;AC=MS:1002877 (observed)
  comment[dissociation method]: empty -> NT=HCD;AC=MS:1000422 (observed, 6103/6103 MS2 scans)
  comment[precursor mass tolerance]: keep 20 ppm (measured precision 8 ppm; search setting stays)
```

`prideqc refine-sdrf-qc` and the SDRF-refinement switches of `analyze` write a refined SDRF with
prideQC's own policy and validate it against the `sdrf-pipelines` 0.1 draft. Do not adopt that file. Take
values from `annotations.tsv` as above, so that every change goes through the tables, the build and the review.

## Step 6: Validate

```bash
parse_sdrf validate-sdrf --sdrf_file <PXD>.sdrf.tsv --template <template1> --template <template2>
```

Use the templates in the SDRF's `comment[sdrf template]` columns and the `parse_sdrf` of sdrf-skills. In
interactive mode, `git submodule update --remote --recursive` first brings the spec up to date; in unattended
mode validate against the bundled spec. Fix the errors a change introduced and validate again. Report which
files and fields were verified and what remains open. For ProteomeXchange datasets, recommend
`/sdrf-skills:sdrf-contribute` only after independent approval of the final file.

## Bruker timsTOF: DIA windows straight from `analysis.tdf`

prideQC reads the whole run; for **one** high-value table on Bruker
`.d` data it is not needed at all, and neither is the download. `analysis.tdf`
inside a `.d` archive is a plain SQLite database, and PRIDE's HTTPS mirror
serves byte ranges — so the ZIP central directory can be read from the tail and
that single member range-fetched. Measured on `PXD052416`: **14.7 MB instead of
2502 MB**, a ~170x reduction.

```bash
sdrf-tools bruker-dia "https://ftp.pride.ebi.ac.uk/.../Blank_BK1_1_1799.d.zip"
sdrf-tools bruker-dia path/to/analysis.tdf --json     # already extracted
```

It reads `DiaFrameMsMsWindows` and reports the isolation windows, the measured
m/z coverage, the collision-energy ramp, and the instrument name from
`GlobalMetadata`. Use it whenever the deposition is timsTOF/diaPASEF and the
manuscript is vague about window placement — on PXD052416 the paper puts the
placement in a supplementary *figure*, i.e. unreadable, while the table has the
numbers.

### The isolation-window trap — read this before filling the column

`comment[isolation window width]` is a **single scalar** (`pattern:
^\d+(\.\d+)?$`, examples 25/8/4). That fits uniform SWATH-style windows.
diaPASEF windows are variable-width by design — 15 distinct widths from 29.52 to
74.51 m/z in PXD052416 — and **no single number is correct** for them.

| Situation | What to write |
|---|---|
| Every window the same width | that width |
| Widths vary (diaPASEF, typical) | `not available`, with the measured table in the report |

Never derive the value from the manuscript instead: "15 windows spanning
400–1000" → `600/15 = 40` produces a width matching **none** of the 15 actual
windows, and it passes both the regex and `parse_sdrf`. A mean or a median is
the same error with more arithmetic. `sdrf-tools bruker-dia` applies this
rule for you and prints the value it would write plus the reason.

This is a spec limitation, not an annotator failure — the column cannot express
what the instrument did (bigbio/sdrf-templates, tracked from #33). Until it can,
`not available` plus the measured table is the honest answer, and the table in
the report is what makes the value recoverable later.

## Important rules

- prideQC needs the raw data; it cannot verify from metadata alone.
- Values are what the run shows, not what was intended: a method file can be overridden at run time.
- Verify every instrument term in OLS (`searchClasses(query="Q Exactive HF-X", ontologyId="ms")`), even when
  prideQC gives the accession.
- Keep prideQC out of the sdrf-skills environment (Step 1.1).
