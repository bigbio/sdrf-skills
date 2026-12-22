# Reference: choosing templates (Step 2 of sdrf-annotate)

The layers, the exclusivity rules, the decision tree, inheritance, common combinations, and how
to read the templates a file already declares. `sdrf-tools contract -t ...` then prints the
columns the chosen set implies; `parse_sdrf list-templates` lists what is installed.

## Template Layers (Methodology — stable across versions)

Templates are organized into layers. Each layer serves a different purpose:

1. **Technology** (REQUIRED — pick exactly one): The measurement technology used.
   - `ms-proteomics` — mass spectrometry experiments
   - `affinity-proteomics` — Olink, SomaScan, and other affinity platforms
   - These are **mutually exclusive**

2. **Sample/Organism** (RECOMMENDED — pick at most one organism template):
   - `human` — Homo sapiens samples
   - `vertebrates` — mouse, rat, zebrafish, etc.
   - `invertebrates` — Drosophila, C. elegans, insects
   - `plants` — Arabidopsis, crops
   - Organism templates are **mutually exclusive** with each other
   - `clinical-metadata` — clinical studies (can combine with organism templates)
   - `oncology-metadata` — cancer studies (extends clinical-metadata)

3. **Experiment** (OPTIONAL — pick any applicable):
   - `cell-lines` — cultured cell lines
   - `dia-acquisition` — DIA/SWATH (extends ms-proteomics)
   - `single-cell` — single-cell proteomics (extends ms-proteomics)
   - `immunopeptidomics` — MHC peptide studies (extends ms-proteomics)
   - `crosslinking` — XL-MS (extends ms-proteomics)
   - `top-down` — intact proteins or middle-down fragments. Record the approach in `comment[top-down approach]` and follow the template's sample modification guidance.
   - `targeted-proteomics` — targeted absolute quantification with labeled spike-in standards. Check the panel name and production technique. PRM or SRM alone does not establish the use of standards.
   - `olink` — Olink PEA (extends affinity-proteomics)
   - `somascan` — SomaScan (extends affinity-proteomics)

4. **Metaproteomics** (SPECIAL — uses its own sample scheme):
   - `metaproteomics` — environmental/microbiome base (excludes sample-metadata)
   - `human-gut` — host-associated microbiome
   - `soil` — soil metaproteomics
   - `water` — aquatic metaproteomics

## Mutual Exclusivity Rules (Methodology)

1. `ms-proteomics` ↔ `affinity-proteomics` — different technologies
2. `human` ↔ `vertebrates` ↔ `invertebrates` ↔ `plants` — pick at most one organism
3. `metaproteomics` **excludes** `sample-metadata` — uses its own sample scheme
4. `olink` and `somascan` extend `affinity-proteomics` — cannot combine with `ms-proteomics`
5. `dia-acquisition`, `single-cell`, `immunopeptidomics`, `crosslinking`, `top-down` and `targeted-proteomics` extend `ms-proteomics` — cannot combine with `affinity-proteomics`

Read `templates.yaml` for the full `excludes` field on each template to verify mutual exclusivity.

## Template Selection Decision Tree (Methodology)

```text
Is it mass spectrometry?
├── YES → ms-proteomics
│   ├── Human samples? → + human
│   │   ├── Cancer study? → + oncology-metadata
│   │   ├── Clinical trial / drug treatment? → + clinical-metadata
│   │   └── Cell lines from human? → + human + cell-lines
│   ├── Mouse/rat/zebrafish? → + vertebrates
│   │   └── Cell lines from animal? → + vertebrates + cell-lines
│   ├── Drosophila/C. elegans? → + invertebrates
│   ├── Plant? → + plants
│   ├── Environmental/microbiome? → metaproteomics (REPLACES organism layer)
│   │   ├── Human gut? → + human-gut
│   │   ├── Soil? → + soil
│   │   └── Water? → + water
│   ├── DIA/SWATH/diaPASEF? → + dia-acquisition
│   ├── Intact proteins or middle-down fragments? → + top-down
│   ├── Targeted absolute quantification with labeled spike-in standards? → + targeted-proteomics
│   ├── Single-cell proteomics? → + single-cell
│   ├── MHC/immunopeptidome? → + immunopeptidomics
│   └── Cross-linking MS? → + crosslinking
│
└── NO (affinity-based) → affinity-proteomics
    ├── Olink? → + olink
    └── SomaScan? → + somascan
```

## Template Inheritance (Methodology)

When templates are combined, the validator merges all columns from all ancestors.
If a parent says OPTIONAL but a child says REQUIRED → REQUIRED wins (strictest requirement).

Read `templates.yaml` to see the full inheritance tree via the `extends` field on each template.
The general structure is:
- `base` → `sample-metadata` → technology + organism + experiment templates
- `base` → `metaproteomics` → environment-specific templates (excludes sample-metadata)

## Common Template Combinations (Methodology)

| Experiment Type | Templates |
|-----------------|-----------|
| Human tissue DDA (label-free or TMT) | `ms-proteomics`, `human` |
| Human cancer clinical trial | `ms-proteomics`, `human`, `clinical-metadata`, `oncology-metadata` |
| Mouse tissue DIA | `ms-proteomics`, `vertebrates`, `dia-acquisition` |
| Human cell line study | `ms-proteomics`, `human`, `cell-lines` |
| Single-cell proteomics (human) | `ms-proteomics`, `human`, `single-cell` |
| Immunopeptidomics (human) | `ms-proteomics`, `human`, `immunopeptidomics` |
| Cross-linking MS (human) | `ms-proteomics`, `human`, `crosslinking` |
| Gut metaproteomics | `ms-proteomics`, `metaproteomics`, `human-gut` |
| Soil metaproteomics | `ms-proteomics`, `metaproteomics`, `soil` |
| Olink plasma study | `affinity-proteomics`, `human`, `olink` |
| SomaScan serum study | `affinity-proteomics`, `human`, `somascan` |
| Drosophila DDA | `ms-proteomics`, `invertebrates` |
| Arabidopsis study | `ms-proteomics`, `plants` |
| Drug treatment study (human cells) | `ms-proteomics`, `human`, `clinical-metadata`, `cell-lines` |

## SDRF 2.0.0

New SDRF files declare `comment[sdrf version]` = `v2.0.0`. What changed against the 1.1.0 draft that matters when annotating:

- **Core templates at 2.0.0**: `base`, `sample-metadata` and `ms-proteomics` are at 2.0.0 (`base` 1.1.0, `sample-metadata`
  1.0.0 and `ms-proteomics` 1.1.0 stay available for files that declare them). The other templates keep their version
  numbers (for example `human` 1.1.0) and now build on the 2.0.0 core, so the same name and version resolve to the 2.0.0
  columns. Declare the core as `NT=ms-proteomics;VV=v2.0.0`.
- **Replicate columns are recommended, not required**: `characteristics[biological replicate]` and
  `comment[technical replicate]` may be left out (validators warn); when present, every row needs a value.
- **No fixed minimum column count**; the named required columns are checked.
- **Immunopeptidomics columns renamed** to `characteristics[mhc protein complex]`, `characteristics[mhc typing]` and
  `characteristics[mhc typing method]`.
- **New**: `comment[associated data file]` / `comment[associated file uri]` for vendor formats that ship several files
  (for example a `.wiff` with its `.wiff.scan`); templates for single-cell, top-down, targeted proteomics, metaproteomics,
  affinity proteomics and metabolomics.
- Validate with `sdrf-pipelines` 2.0.0 or later; older validators read the 1.1.0 draft.

### Legacy forms (SDRF 1.x, lesSDRF)

`sdrf-tools structure` reports the first seven as `legacy-format`; `parse_sdrf` reports the next
two (`structure` also reports the reserved-word case). No checker reports the last two directly: an
uppercase column name shows up only when the column is required, as that required column missing,
and the accession prefix SHOULD be in capitals but is compared case-insensitively (README.adoc
§Format rules, §Table Cell values). `sdrf-tools fix` rewrites both. Fix each when you revise the
file (README.adoc §Migrating from 1.x to 2.0.0, §Format rules, §Table Cell values):

| Legacy form | 2.0.0 form |
|---|---|
| `comment[sdrf version]` `v1.1.0` / `v1.2.0` / `v1.0.x` | `v2.0.0` |
| `ms-proteomics v1.1.0`, `base v1.1.0`, `sample-metadata v1.0.0` in `comment[sdrf template]` | the core at `v2.0.0` (other templates keep their version: `human v1.1.0` is current) |
| `comment[dia method]` | no such column; the DIA variant goes into `comment[proteomics data acquisition method]` (`NT=diaPASEF;AC=PRIDE:0000650`, `NT=SWATH MS;AC=PRIDE:0000447`) |
| `comment[tool metadata]` | no such column; the tool goes into `comment[sdrf annotation tool]` |
| `characteristics[MHC class]`, `[MHC allele]`, `[HLA typing]`, `[HLA typing method]` | `characteristics[mhc protein complex]`, `[mhc typing]`, `[mhc typing method]` |
| `TA=['C']` | `TA=C` (several residues: `TA=S,T,Y`) |
| `comment[MS2 analyzer type]`, `comment[depletion]`, `characteristics[strain/breed]`, `characteristics[ecotype/cultivar]`, `characteristics[cultured cell]` (renamed, not only recased) | `comment[ms2 mass analyzer]`, `characteristics[depletion]`, `characteristics[strain or breed]`, the `cell-lines` template's `characteristics[cell line]` |
| `Not available`, `Not Applicable` | `not available`, `not applicable` |
| `AC=MS:1001911;NT=Q Exactive` | `NT=Q Exactive;AC=MS:1001911` (`NT` first, then `AC`) |
| uppercase column names (`Characteristics[Organism]`, `Comment[Instrument]`) | lowercase (`characteristics[organism]`, `comment[instrument]`) |
| `AC=Unimod:4` | `AC=UNIMOD:4` |

## How to Detect Templates from Existing SDRF

When an SDRF file already exists, detect templates from:
1. **Metadata column**: `comment[sdrf template]` → e.g., `NT=ms-proteomics;VV=v2.0.0`
2. **Organism**: `characteristics[organism]` → Homo sapiens = human, Mus musculus = vertebrates
3. **Technology type**: "proteomic profiling by mass spectrometry" → ms-proteomics
4. **Acquisition method**: `comment[proteomics data acquisition method]` → DIA = dia-acquisition
5. **Cell line columns present**: `characteristics[cell line]` → cell-lines
6. **MHC columns present**: `characteristics[mhc protein complex]` → immunopeptidomics
7. **Crosslinker columns**: `comment[cross-linker]` → crosslinking
8. **Single cell columns**: `characteristics[single cell isolation protocol]` → single-cell
9. **Environmental columns**: `characteristics[environmental sample type]` → metaproteomics
10. **Oncology columns**: `characteristics[tumor grading]` → oncology-metadata
11. **Olink columns**: `comment[panel name]` (or legacy `comment[olink panel]`) → olink
12. **SomaScan columns**: `comment[somascan menu]` → somascan
