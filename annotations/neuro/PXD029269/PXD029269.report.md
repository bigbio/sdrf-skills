# PXD029269: BLOCKED (DiLeu 12-plex channels cannot be written with the current tools and label terms)

Boost-DiLeu intact N-glycoproteomics of HeLa digests and human CSF, Alzheimer disease (AD) versus non-AD donors (Wang et al., Anal Chem 2022, doi:10.1021/acs.analchem.2c01773, PMC9966376). No SDRF was built. The dataset is neuro-related.

## Why blocked

The CSF runs are DiLeu 12-plex multiplexes and the channel-to-subject map is documented. It cannot be expressed:

- `sdrf-tools build` recognises only TMT, iTRAQ and SILAC channel labels (`CHANNEL_RE` in `tools/build.py`). It treats any other label as label-free and refuses two sources on one raw file.
- `comment[label]` in `ms-proteomics` 2.0.0 must be a PRIDE ontology term (error level). An OLS search for "DiLeu" returns MS reagent-group and UNIMOD 4-plex terms, no PRIDE term and no 12-plex channel. Channel values such as `DiLeu115a` were not tried against `parse_sdrf`.

Some published DiLeu datasets in sdrf-annotated-datasets (PXD017415, PXD019770) write one row per file with a generic labelling term. That would merge the five AD and five non-AD subjects of each CSF run into one row and drop the documented map, so it was not done.

## Channel map recovered (supplement Table S1, `evidence/Table_S1.xlsx`)

| channel | LID-nr | age | sex | group |
|---|---|---|---|---|
| 115a | 3382 | 84 | male | AD |
| 116a | 3625 | 70 | male | AD |
| 117a | 3699 | 75 | male | AD |
| 117c | 3751 | 73 | male | AD |
| 118c | 3600 | 77 | male | AD |
| 116b | 3451 | 73 | male | non-AD (cognitively impaired, biomarker negative) |
| 116c | 3496 | 75 | male | non-AD |
| 117b | 3509 | 67 | male | non-AD |
| 118a | 3628 | 75 | male | non-AD |
| 118b | 3594 | 72 | male | non-AD |

- 118d: boosting channel, CSF pooled from AD and non-AD donors at 3:5 (900 ug glycoproteomics, 300 ug global proteomics). The paper names 118d as the boosting channel in the HeLa experiments and describes the CSF study as Boost-DiLeu at a 30x ratio; PRIDE says 118d was the boosting channel.
- 115b: not assigned in Table S1 (unused).
- HeLa boost experiments: 10 ug each in 115a, 115b, 116a; booster 118d at 0, 30x, 50x or 100x (paper). The SDS versus RapiGest runs are named `..._DiLeu_118d_...`.

## Open points to settle when it is unblocked

- The HeLa files named `1230ug` do not match the 30x ratio the paper gives for the injection-time test.
- Instrument: the paper names an Orbitrap Fusion Lumos for glycopeptides and a Q Exactive HF for global proteomics (supplement); PRIDE lists only the Lumos. Raw headers were not read.
- Search settings (paper, PRIDE): Byonic in PD 2.1, trypsin, 15 ppm / 0.03 Da, Carbamidomethyl (C) and 12-plex DiLeu (N-term, K, +145.12801) fixed, Oxidation (M), Deamidated (N,Q) and N-glycosylation variable. The `.msf` files were not read.

## What would unblock

DiLeu 12-plex channel support in `sdrf-tools build` and an accepted `comment[label]` encoding for the channels (PRIDE terms, or a maintainer decision).

## Sources read

PRIDE record and file list, article XML/text (PMC open-access bucket), Supporting Information and Table S1 (BioStudies). Tables S2-S5 were converted but not used.
