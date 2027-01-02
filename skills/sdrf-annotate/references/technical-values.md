# Reference: finding technical values (Step 5 of sdrf-annotate)

Instrument, modifications, cleavage agent, labels, acquisition method, and raw-file verification.

## Step 5: Fill Technical Metadata

> Put settings supported for every affected row in `technical.tsv` (Step 3.3) and file-specific settings in `runs.tsv` (Step 3.4).

### 5.1 Instrument
```text
searchClasses(query="Q Exactive", ontologyId="ms")
Format in SDRF: NT=Q Exactive;AC=MS:1001911
```

The label must be the OLS label of the accession: `Q Exactive` is MS:1001911,
`Q Exactive Plus` MS:1002634, `Q Exactive HF` MS:1002523, `Q Exactive HF-X`
MS:1002877. `NT=Q Exactive HF;AC=MS:1001911` is a label/accession mismatch that
`tools check` reports and that silently misstates the model.

If validation complains about an instrument term, verify the accession before
rewriting the instrument. A warning usually means the *label* does not match the
accession: MS:1001910's official label is `Orbitrap Elite`, so
`NT=LTQ Orbitrap Elite;AC=MS:1001910` warns even though the accession is real.
Write the OLS label of the accession you mean (check it in OLS, not from memory).

Do not take `Q Exactive`, `Q Exactive HF`, `LTQ Orbitrap` or `LTQ Orbitrap Velos` from PRIDE's `instruments` field alone:
each often stands for another model ([gather-context.md](gather-context.md#instrument-and-the-other-acquisition-columns)).

For hybrid instruments, verify the installed system separately from the controller label and the analyzer used at each MS level. Check the reference m/z when comparing resolving powers.

### 5.2 Modifications — CRITICAL

First check what `comment[modification parameters]` describes in the selected template.

- For `ms-proteomics`, use the search settings in §5.2.1.
- For `top-down`, record modifications known or expected in the sample, with evidence for their scope. An observed modification can support a sample annotation without establishing a fixed or variable search setting. An intact protein can carry modifications even when the search specifies no fixed modification.
- For `targeted-proteomics`, include the documented heavy label of the spike-in standards here and check the study sample's own label separately (§5.4).

Use EXACT UNIMOD accessions. Common setup:
```text
Column 1: NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=Fixed
Column 2: NT=Oxidation;AC=UNIMOD:35;TA=M;MT=Variable
Column 3: NT=Acetyl;AC=UNIMOD:1;PP=Protein N-term;MT=Variable
```
**Double-check**: UNIMOD:1 = Acetyl, UNIMOD:21 = Phospho. Most common swap!
For TMT: UNIMOD:737 (TMT6/10/11plex) or UNIMOD:2016 (TMTpro 16/18plex)

#### 5.2.1 Read configured modifications and tolerances from the deposited search

Open the deposited search files before writing the columns. They often contain both the channel-to-sample map (Step 1.1) and the search parameters. PRIDE can report "No PTMs are included in the dataset" even when the search used several.

Map each configuration or parameter export to the experiments and runs it covers. For tolerances, check the search stage (first or main), analyzer, units and scope of any optimization. Verify implicit units against the exporting software version.

Prefer the applicable deposited setting when the manuscript disagrees and cite both, as a `conflict` on the claim with `rule: search` ([gather-context.md](gather-context.md) §1.6). Use Methods to fill a gap only for the same workflow and when consistent with the deposit. If results contradict the paper without revealing the configured value, record the conflict with `status: unresolved` and leave the value unavailable where allowed. Measured errors, software defaults and observed PTMs alone cannot establish search tolerances or fixed and variable modification roles.

**Run the reader, do not write a parser.** Download the small search file (they are KB, not
GB - except PD, below) and run:

```bash
sdrf-tools search-params mqpar.xml        # or summary.txt, *.apar, fragger.params, report.log.txt, x.msf
```

It prints `column<TAB>value` rows for `comment[modification parameters]` (one ` | `-separated
row, `PP=` for terminal mods), `comment[cleavage agent details]` and both tolerances, then
`# unmapped` (look each up in OLS; never guess the accession) and `# notes` (e.g. MaxQuant's
per-analyzer MS/MS tolerance: pick the instrument's MS2 analyzer). MaxQuant also yields the
file → experiment/fraction map, and TMT/iTRAQ/SILAC labels from `mqpar.xml`. MaxQuant 2.x
`parameters.txt` has **no** modifications - use `summary.txt` or `mqpar.xml`; MaxQuant ≤ 1.5
`summary.txt` has **no** fixed modifications - use `parameters.txt` or `mqpar.xml`. When neither
`mqpar.xml` nor a tolerance is deposited, a `combined.zip` usually still holds
`combined/andromeda/*.apar` (precursor and fragment tolerance, mods, enzyme); range-read it out of
the ZIP and run the reader on it.
The table below is where each engine keeps them, for a file the reader does not cover.

| Search engine | Deposited file | Where the modifications are |
|---|---|---|
| Proteome Discoverer | `.msf`, `.pdStudy`, `.pdResult` (SQLite) | `Workflows` table → processing-node XML |
| MaxQuant | `mqpar.xml`, `summary.txt` (`parameters.txt` in 1.x only), `combined/andromeda/*.apar` | `Fixed modifications` / `Variable modifications` |
| FragPipe / MSFragger | `fragger.params` | `table.fix-mods` / `table.var-mods` |
| DIA-NN | `report.log.txt` / logged command line | `--fixed-mod`, `--var-mod` (`--unimod4` = fixed Carbamidomethyl) |
| Spectronaut / SpectroMine | `*_ExperimentSetupOverview_*.txt` (BGS/Biognosys export), `*_AnalysisLog.txt`; `.psar` / exported settings (UTF-16 strings) | `Pulsar Search\Modifications` block: `Fixed Modifications::` / `Variable Modifications: :` (same `Name (residues)` spelling as MaxQuant) |

**Proteome Discoverer `.msf` — read it, never download a multi-GB one.** `.msf`/`.pdResult` are SQLite
databases and routinely multi-GB (10.5 GB in the case below). Open one only on the gather-context 1.3d trigger
for parameters inside binary result files (modifications or tolerances only from prose, an unclear position or
label, or paper and archive disagreeing). A small one (tens of MB): download it and run `sdrf-tools search-params`. A large one: read it with HTTP
byte-range requests over the SQLite pages, the same way you range-read a ZIP central
directory. The `Workflows` table stores each processing node's XML, which names every
modification verbatim with its purpose, its UNIMOD id and its target:

| XML `IntendedPurpose` | SDRF |
|---|---|
| `StaticModification` | `MT=Fixed`, residue → `TA=` |
| `DynamicModification` | `MT=Variable`, residue → `TA=` |
| any `…TerminalModification` (e.g. `StaticTerminalModification`) | same `Fixed`/`Variable` split, terminus → `PP=`, **never** `TA=` |

`UnimodAccession="4"` → `AC=UNIMOD:4`. The node XML also carries `CleavageReagent`. Check the physical digestion separately (§5.3).

*Worked example (PXD048052)*: the paper was closed (abstract only), and the producer
reasoned that the "microHOLD" single-cell protocol skips reduction/alkylation, so it
omitted Carbamidomethyl and set `comment[reduction reagent]` and
`comment[alkylation reagent]` to `not applicable`. The deposited PD `.msf` said
otherwise — `StaticModification` Carbamidomethyl/+57.021 Da (C), `UnimodAccession="4"`;
`DynamicModification` Oxidation/+15.995 Da (M), `UnimodAccession="35"`;
`StaticModification` + `StaticTerminalModification` TMT6plex (K / Any N-Term),
`UnimodAccession="737"`; `CleavageReagent` Trypsin (Full). Both missing modifications
had to be added and the reagent claims retracted.

**Reserved word for an undocumented reagent.** A fixed Carbamidomethyl in the deposited
search means alkylation was in the search space. If no primary source states which
reagent the prep used, set `comment[reduction reagent]` / `comment[alkylation reagent]`
to `not available` (used, unspecified) — **not** `not applicable`, which asserts the step
did not happen and contradicts the search you just read.

**Domain traps — verify, don't reflex** (each is validator-clean when wrong):
- **Dimethyl**: OLS returns `UNIMOD:510` for "Dimethyl" — that is
  `Dimethyl:2H(4)13C(2)` (+6). The plain light label is `UNIMOD:36`; heavy **+8
  is `UNIMOD:330`**. Match the mass to the labelling scheme; don't take the first hit.
- **Carbamidomethyl cuts both ways — the deposited search decides.** Do NOT
  assert `NT=Carbamidomethyl;AC=UNIMOD:4` when a primary source *explicitly*
  documents that reduction/alkylation was omitted (common in SCP protocols) — it
  is then wrong on every row and passes validation. But the inverse error is just
  as real: do NOT drop a Carbamidomethyl that the deposited search declares
  `Fixed` merely because the wet-lab reagent is unstated (§5.2.1, PXD048052).
  Silence about the prep is not evidence of no alkylation. When the deposited
  search params and the paper's Methods disagree, the search params win
  (search settings: deposited parameter file > paper Methods > PRIDE data-processing protocol >
  PRIDE fields; see Weighing the sources in gather-context.md).
- **Cell-line identity is a research task, not a lookup.** Pierce HeLa digest
  standard is **HeLa S3** (`CVCL_0058`), not parental HeLa (`CVCL_0030`);
  ATCC-purchased Jurkat is the **E6-1 clone** (`CVCL_0367`), not the naive
  `CVCL_0065`. Both wrong answers are validator-clean — confirm against the
  vendor's page, not just the name.
- **"Single-cell-equivalent" is a mass, not a count.** `0.5 ng ≈ 2–3 cells` is a
  dilution standard; annotate the mass, not `cells per well = 2`.
- **`developmental stage` is the DONOR's stage**, not a cell's maturation state
  (e.g. not an oocyte's IVM state) — the obvious-looking column is the wrong one.

### 5.3 Cleavage agent

Use preparation evidence for `comment[cleavage agent details]`. For example, an unspecific search on endogenous peptides can accompany a protocol with no digestion. Record the search rule separately when it differs from the preparation; a disagreement between sources about the enzyme used is a `conflict` with `rule: preparation` ([gather-context.md](gather-context.md) §1.6).

```text
searchClasses(query="Trypsin", ontologyId="ms")
Format: NT=Trypsin;AC=MS:1001251
```

### 5.4 Labels
- Label-free: `label free sample`
- TMT: `TMT126`, `TMT127N`, `TMT127C`, etc. (one row per channel per file)
- SILAC: `SILAC light`, `SILAC heavy`

For targeted assays, check whether the study analytes were labeled or heavy peptides were added as standards. A heavy mass shift alone cannot distinguish these designs. When reporting quantitative output, verify the run or channel identifiers and measured quantities in the deposited export.

### 5.5 Acquisition method (PRIDE-first — required)
Column: `comment[proteomics data acquisition method]`

1. Look up terms under parent **`PRIDE:0000659`** (Proteomics data acquisition method)
   in the **PRIDE** ontology (OLS children/descendants of that parent).
2. Prefer PRIDE over PSI-MS for this column whenever a PRIDE child exists.
3. Write the **canonical case-sensitive** `NT=…;AC=…` form (labels must match OLS):

| Mode | Value |
|------|--------|
| DDA | `NT=Data-dependent acquisition;AC=PRIDE:0000627` |
| DIA (incl. SWATH / diaPASEF flavours) | `NT=Data-independent acquisition;AC=PRIDE:0000450` |
| SRM / MRM | `NT=Selected reaction monitoring;AC=PRIDE:0000630` |
| PRM | `NT=Parallel reaction monitoring;AC=PRIDE:0000629` |

Do **not** write plain text, `NT=`-only, or PSI-MS accessions (e.g. `MS:1000206`) for
this column when the PRIDE term above applies.

**Exception — `dia-acquisition@1.1.0` in the shipped `parse_sdrf`.** That template
restricts the column to the single exact value `Data-independent acquisition` and
**rejects** `NT=Data-independent acquisition;AC=PRIDE:0000450` ("must be one of the
allowed values", exit 1). When the file declares `dia-acquisition`, write the bare
label and record the PRIDE accession in the report; the NT/AC form makes the file
fail validation. Note that `sdrf-tools contract -t dia-acquisition` still prints the
NT/AC form for this column, so the contract and the template disagree; the value
validator is what fails, so follow it.

### 5.6 Verify acquisition values by file

Map each claimed value to the exact deposited filename. Native headers, embedded methods, scan records or a deposited run log can establish coverage without full RAW conversion. A documented mapping from files to a shared method can support its common settings. Check for changes across batches and fractions, even when the filenames share a prefix.

- **Date.** Use the acquisition timestamp or a run-specific log. Check what a vendor creation time represents and retain its field name and time zone when known. Filename prefixes, upload dates and search import timestamps can refer to other events.
- **Method.** Check active scan events and overrides, including stepped collision energy, isolation width and resolving power. Distinguish programmed values from observations in executed scans. A method name alone can miss overrides.

For optional RAW analysis with prideQC, see [techrefine.md](techrefine.md). Record the files each source covers and any gaps in the evidence manifest (Step 9.5).

**Bruker timsTOF / diaPASEF — the DIA windows are readable without any of that.**
`analysis.tdf` inside a `.d` archive is a SQLite database, so one member of the ZIP
can be range-fetched (14.7 MB rather than a 2.5 GB download) and read directly:
```bash
sdrf-tools bruker-dia "<url of the .d.zip>"
```
It reports the isolation windows, m/z coverage and CE ramp. Fill
`comment[isolation window width]` from it and **only** from it: diaPASEF windows are
variable-width, the column is a single scalar, and deriving one from the manuscript
("15 windows spanning 400–1000" → 40) yields a width matching no actual window while
passing both the regex and `parse_sdrf`. When the widths vary, the honest value is
`not available` with the measured table in the report — see ``techrefine.md``.
