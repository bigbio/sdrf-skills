# Reference: verifying technical metadata from the raw files (Step 5.6 of sdrf-annotate)

# SDRF Technical Metadata Refinement Workflow

> **Bundle paths.** `spec/`, `tools/` and `data/` ship with this skill, not with your working
> directory. Resolve every such path below against the bundle root (`SDRF_SKILLS_ROOT`, else
> `CLAUDE_PLUGIN_ROOT`, else your sdrf-skills checkout): `${SDRF_SKILLS_ROOT:-${CLAUDE_PLUGIN_ROOT}}/spec/sdrf-proteomics/TERMS.tsv`.
> The helpers are the `sdrf-tools` command (install notes: `setup.md`; check with `sdrf-tools doctor`); no `PYTHONPATH` or bundle-root variable is needed to run them.
> Files the user is annotating stay relative to the working directory.

You are guiding the user through refining SDRF technical metadata using **techsdrf** —
a CLI tool that downloads raw MS files, analyzes them with pyopenms, and auto-detects
instrument parameters, mass tolerances, PTMs, and DDA/DIA mode.

This workflow verifies and corrects technical columns that are often filled manually
from PRIDE metadata or publications, which may be incomplete or inaccurate.

## Step 1: Check Prerequisites

### 1.1 Verify techsdrf is installed
```bash
techsdrf --version
# If not installed (techsdrf is not on PyPI):
pip install git+https://github.com/bigbio/techsdrf.git
```

### 1.2 Verify raw file converters (as needed)
- **Thermo .raw files**: ThermoRawFileParser is required
  ```bash
  conda install -c bioconda thermorawfileparser
  ```
- **Bruker .d / SCIEX .wiff files**: msconvert (ProteoWizard) is required
  ```bash
  # Check availability:
  msconvert --help
  ```
  For Bruker DIA **isolation windows** specifically, no converter and no download
  are needed — `sdrf-tools bruker-dia` range-reads `analysis.tdf` out of the
  archive. See the Bruker section below.

If converters are missing, inform the user which file types cannot be processed
and suggest installation commands. techsdrf will skip files it cannot convert.

In unattended mode (SKILL.md Step 0), install nothing. If techsdrf or a needed converter is
missing, skip this workflow and record that under `limitations`.

## Step 2: Choose Refinement Mode

Present the three modes and help the user choose. In unattended mode (SKILL.md Step 0),
use Mode B when the raw files are already local, Mode A only when the request asks for raw-file
verification, and otherwise skip this workflow and note under `limitations` that technical
values were not verified from raw files.

### Mode A — Refine from PRIDE (recommended for PXD datasets)
Downloads raw files from PRIDE, analyzes them, and refines the SDRF.
```bash
techsdrf refine -p PXD###### -s input.sdrf.tsv -n 1 -o refined.sdrf.tsv -v
```
**Use when**: The user has a PXD accession and an SDRF file to refine.

### Mode B — Refine from local files
Points to a local directory of raw files instead of downloading from PRIDE.
```bash
techsdrf refine -d /path/to/raw/files -s input.sdrf.tsv -o refined.sdrf.tsv -v
```
**Use when**: The user already has raw files locally.

### Mode C — Info only (inspect without refining)
Inspects the current SDRF technical metadata without downloading or analyzing files.
```bash
techsdrf info -s input.sdrf.tsv
```
**Use when**: The user wants a quick check of what technical metadata is declared.

## Step 3: Configure Analysis

Help the user set the right options for their analysis (in unattended mode, keep the
defaults, except `-n 1` in Mode A):

### 3.1 Number of files to analyze

- Read [headers or run logs](technical-values.md#56-verify-acquisition-values-by-file) first: a bounded header read
  (gather-context 1.3d) settles most acquisition values without downloading a raw file.
- Mode A downloads whole raw files, which gather-context 1.3d allows only as a last resort. Then always pass
  `-n 1` (also unattended), and say in the claim why the header did not settle the value. Cover any other
  instrument or method group with bounded header reads, never a second whole file; what they leave open goes
  under `uncertainties`.
- With local files (Mode B), use `-n 3` (default), `-n 5`, `-n 10` or `-a` to explore the methods. Check which
  fractions, batches and methods the sample covers. Never use `-a` in Mode A.

Apply sampled settings only to the files actually examined or explicitly mapped to that method. Even a shared method cannot establish a shared acquisition date.

### 3.2 File type filter
- `-t raw`: Thermo .raw files only
- `-t d`: Bruker .d directories only
- `-t wiff` or `-t wiff2`: SCIEX files only
- If not specified, techsdrf processes all supported file types

### 3.3 Tolerance unit
- `-u ppm` (default): Report mass tolerances in parts per million
- `-u Da`: Report mass tolerances in Daltons

### 3.4 PTM detection
- By default, techsdrf performs three tiers of PTM detection
- `--skip-ptm`: Skip PTM detection (faster, use if only instrument/tolerance info needed)

### 3.5 Keep downloaded files
- `--keep-files`: Retain downloaded raw and converted mzML files after analysis
- By default, files are cleaned up to save disk space

## Step 4: Run techsdrf

### 4.1 Present the full command
Assemble the command with all chosen options and present it to the user:
```bash
techsdrf refine \
  -p PXD###### \
  -s input.sdrf.tsv \
  -n 1 \
  -o refined.sdrf.tsv \
  -v
```

### 4.2 Explain what happens
The techsdrf pipeline runs these stages:
1. **Download** — Fetches N raw files from PRIDE (or reads local files)
2. **Convert** — Converts raw files to mzML using ThermoRawFileParser or msconvert
3. **Analyze** — Parses mzML with pyopenms to extract instrument metadata, scan characteristics, and spectra
4. **Detect** — Determines instrument model, acquisition mode, fragmentation, tolerances, labels, and PTMs
5. **Compare** — Compares detected parameters against declared values in the SDRF
6. **Refine** — Produces a refined SDRF with corrected/added technical metadata

### 4.3 The user runs the command
The user executes the command in their terminal (in unattended mode, run it yourself).
techsdrf produces:
- Console output with detected parameters and comparison results
- A refined SDRF file (if `-o` was specified)

## Step 5: Interpret Results

Parse the techsdrf output and explain each detected parameter:

### 5.1 Instrument detection
| Detected Field | Source | Example |
|---------------|--------|---------|
| Instrument model | Raw file header | Q Exactive HF-X |
| Serial number | Raw file header | Exactive Series slot #1234 |
| Mass analyzer | Scan metadata | orbitrap |

**What to check**: Does the detected model match what's in the SDRF? PRIDE often
has generic names (e.g., "Q Exactive") while raw files have the specific model
(e.g., "Q Exactive HF-X").

### 5.2 Acquisition mode
| Detected Field | Method | Example |
|---------------|--------|---------|
| DDA vs DIA | Spectrum analysis | `NT=Data-dependent acquisition;AC=PRIDE:0000627` |

**What to check**: Is the acquisition method in the SDRF correct? Misclassification
of DDA as DIA (or vice versa) affects which analysis pipelines can be used. Write the value in
`comment[proteomics data acquisition method]` as a descendant of `PRIDE:0000659` — DDA `PRIDE:0000627`,
DIA `PRIDE:0000450`; when techsdrf identifies a named DIA variant, prefer its specific accession
(diaPASEF `NT=diaPASEF;AC=PRIDE:0000650`, SWATH `NT=SWATH MS;AC=PRIDE:0000447`); plain DIA `PRIDE:0000450`
remains acceptable. There is no `comment[dia method]` column.

### 5.3 Fragmentation
| Detected Field | Source | Example |
|---------------|--------|---------|
| Dissociation method | MS2 scan metadata | HCD |
| Collision energy | Scan parameters | 28 NCE |

**What to check**: Does the SDRF declare the correct fragmentation method?
Multiple methods may be used (e.g., HCD + EThcD for different scans).

### 5.4 Mass tolerances
| Detected Field | Method | Example |
|---------------|--------|---------|
| Precursor tolerance | Gaussian fitting (RunAssessor) + param-medic | 10 ppm |
| Fragment tolerance | Gaussian fitting (RunAssessor) + param-medic | 20 ppm |

These estimates can prompt a check of the [deposited search settings](technical-values.md) (§5.2.1). Keep the configured search tolerances in the SDRF.

### 5.5 Labels
| Detected Field | Method | Example |
|---------------|--------|---------|
| TMT/iTRAQ | Reporter ion detection (100-140 m/z) | TMT10plex |
| SILAC | Known mass shift patterns | not detected |

Resolve unexpected shifts against the sample and channel map. Check for labeled internal standards in unlabeled study samples.

### 5.6 PTM detection (three tiers)
| Tier | Method | Example |
|------|--------|---------|
| 1. Reporter/diagnostic ions | Known ion signatures (100-140 m/z) | TMT reporter ions |
| 2. Diagnostic ions + neutral losses | Characteristic fragment patterns | Phospho (H3PO4 loss at 97.98 Da) |
| 3. Open mass shifts | Poisson-tested mass deltas | Oxidation (+15.995 Da) |

A search can allow a modification with no observed hits, and a diagnostic ion can occur for a modification outside the search. Check discrepancies against the deposited search for search parameters and against sample evidence for top-down modifications ([technical values, §5.2](technical-values.md)).

### 5.7 Comparison summary
techsdrf reports each parameter with a status:
- **MATCH** — SDRF value matches detected value
- **MISMATCH** — SDRF value differs from detected value (flag for correction)
- **MISSING_SDRF** — Detected in raw data but not declared in SDRF (flag for addition)
- **IMPROVED** — Detected value is more specific than SDRF value (e.g., "Q Exactive" → "Q Exactive HF")

List MISMATCH and MISSING_SDRF items with the evidence for accepting or rejecting each proposal.

## Step 6: Apply Refinements

### 6.1 If techsdrf produced a refined SDRF file
Present the differences between original and refined SDRF:
```text
CHANGED: comment[instrument] — "Q Exactive" → "Q Exactive HF-X" (NT=Q Exactive HF-X;AC=MS:1002877)
KEEP: comment[precursor mass tolerance] — configured 20 ppm, estimated 10 ppm
ADDED:   comment[dissociation method] — "HCD" (was empty)
KEEP: comment[modification parameters] col 3 — Phospho configured as variable, no hits observed
```

### 6.2 Let user approve/reject each change
For each changed column:
- Show the old value and the new value
- Explain WHY techsdrf made this change (what evidence from raw data)
- Let the user approve or reject the individual change

In unattended mode (SKILL.md Step 0), accept only directly verified acquisition values for empty or `not available` cells on files techsdrf analyzed. Keep other declared values and record conflicts under `limitations`. Estimates and detected PTMs cannot override search parameters.

Write accepted file-specific values into `runs.tsv`. Use `technical.tsv` only for values supported across every affected file. Rebuild, validate and repeat independent review (SKILL.md Steps 6, 9 and 9.5). Cite the source and file coverage in the manifest.

### 6.3 If the user is working on an in-memory SDRF from `/sdrf-skills:sdrf-annotate`
Show the proposed corrections with the files they cover:
```text
For S1_IP_1.raw:
  comment[instrument]: NT=Q Exactive HF-X;AC=MS:1002877
  comment[dissociation method]: NT=HCD;AC=MS:1000422
```

## Step 7: Post-Refinement

### 7.1 Update spec to latest version
Before validating, ensure the SDRF specification and templates are up to date:
```bash
git submodule update --remote --recursive
```
This pulls the latest column definitions (`spec/sdrf-proteomics/TERMS.tsv`) and
template versions (`spec/sdrf-proteomics/sdrf-templates/templates.yaml`).
Validation against outdated templates may miss new required columns or accept
deprecated formats.
In unattended mode (SKILL.md Step 0), skip this update and validate against the bundled spec.

### 7.2 Validate with sdrf-pipelines
**Always** run programmatic validation on the refined SDRF before presenting
results to the user:
```bash
parse_sdrf validate-sdrf \
  --sdrf_file refined.sdrf.tsv \
  --template <template1> \
  --template <template2>
```
Detect templates from `comment[sdrf template]` columns in the SDRF.
If `parse_sdrf` is not installed, tell the user: `pip install sdrf-pipelines`

If validation finds errors introduced by the refinement, fix them and re-run
until validation passes (or only warnings remain).

### 7.3 Contribute
Report which files and fields were verified and any remaining gaps. For ProteomeXchange datasets, recommend `/sdrf-skills:sdrf-contribute` only after independent approval of the final file.

## Bruker timsTOF: DIA windows straight from `analysis.tdf`

techsdrf needs the raw files converted; for **one** high-value table on Bruker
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

## What techsdrf Detects

| Parameter | Detection Method |
|-----------|-----------------|
| Instrument model + serial | Raw file header parsing |
| DDA vs DIA | Spectrum analysis (isolation window patterns) |
| Fragmentation method (HCD/CID/ETD/EThcD) | MS2 scan metadata |
| Precursor mass tolerance | Gaussian fitting (RunAssessor) + param-medic dual estimation |
| Fragment mass tolerance | Gaussian fitting (RunAssessor) + param-medic dual estimation |
| Labels (TMT/iTRAQ) | Reporter ion detection in 100-140 m/z range |
| PTMs (phospho, glyco, etc.) | Diagnostic ions + neutral losses + open mass shifts |
| Variable modifications | Open mass-shift analysis with Poisson statistical testing |

## Important Rules

- techsdrf requires actual raw MS files — it cannot refine from metadata alone
- For Thermo .raw files, ThermoRawFileParser must be installed
- Detected parameters are empirical — they reflect what's IN the raw data, not what was intended
- Resolve PTM discrepancies as in §5.6. Document unexplained observations under `limitations`.
- Always verify instrument ontology terms via OLS after techsdrf detection:
  ```text
  mcp OLS → searchClasses(query="Q Exactive HF-X", ontologyId="ms")
  ```
