# Double-annotated datasets: ours (annotations/neuro) vs theirs (bigbio/sdrf-annotated-datasets)

25 datasets compared (PXD004437, PXD037430, PXD051319 skipped). Read-only. All 25 diffed programmatically against the PRIDE record and file list.
Theirs = open PR head, or `main` where not in a PR. PR 8377 (PXD006754) is a sandbox BLOCKED draft.

Score: ours 18, theirs 4, equal 2, unclear 1.

Depth: A = key difference checked at a primary source (deposited file, raw header, paper text) by me in this pass; B = checked against PRIDE record / paper text and both evidence manifests; C = mainly programmatic diff, relying on manifest quotes or the PRIDE record.

| Accession | Better | Reason | Depth |
|---|---|---|---|
| PXD005119 | ours | Theirs declares fixed Carbamidomethyl for undigested, non-alkylated Abeta (no Cys); ours also has age/sex for 3 donors (matched via MGF scans, from manifest) | B |
| PXD006552 | ours (slight) | Same sample mapping; ours adds PMI, dates, enrichment, frontal cortex instead of "frontal lobe" | C |
| PXD006754 | ours | Theirs (blocked sandbox) encodes input runs as fraction 2 of the IP sample, puts acetyl on input, omits Lys-C; genotype per channel agrees | C |
| PXD009166 | ours | Theirs lost the 5XFAD genotype (16 rows: AD mice called wild type); deposited Sample_grouping.txt confirms ours | A |
| PXD014163 | ours | Flp-In T-REx 293 (CVCL_U427) per paper quote; theirs falls back to parental HEK293 | B |
| PXD021137 | ours | Theirs swaps the two experiments in all 88 rows: supplement contusion-serum table uses gi accessions with top ProtScore 371.06 = Heidi report; plasma table uses sp accessions with 579.56 = Charlotte/CH report | A |
| PXD023866 | theirs | LP_test_5/6 are the two FTD_C9 (male) lines by elimination (Table S1 columns, 6+8+2=16); ours left 4 rows "not available". Theirs lacks biological replicate | A |
| PXD024891 | equal | Same mapping; differ on precursor tolerance (ours 20 ppm true tolerance, theirs 50 ppm search window - theirs arguably the convention) and UNIMOD choice for N-term Cys | B |
| PXD027864 | ours | Theirs says PRM (it is DDA-PASEF), disease "not available" (glioma), no seizure grouping or factor | A |
| PXD044776 | ours | Channels are pools of 4 rats: ours "pooled", theirs biological replicate 1; channel/genotype map agrees | B |
| PXD046189 | ours | Theirs has no cell line, genotype or factor, disease "not available" | B |
| PXD054341 | ours | Sex (male, paper abstract), age, two instruments per raw header (theirs one, G2-S MS); I confirmed only the non-S2_T header. Theirs file names follow the inner .raw folder (with a space), not the deposit | A/B |
| PXD054488 | ours | Theirs data files are inner folder names not in PRIDE (e.g. Sample-Brown1_run-1072...d for Brown1.d.zip); ours says diaPASEF. Replicate level (biological vs technical) is debatable; paper says "biological triplicate" for spots of one section | B |
| PXD054777 | equal | Ours: SWATH MS, female IGO rows. Theirs: search mods read from deposited SWATH_Library (ours "not available" although our own library_mods.txt shows C[CAM] on almost all Cys) and pooled individuals marked | B |
| PXD055254 | ours (slight) | Ours keeps fetal age 17W and fetal individual; theirs calls all samples "normal". Near equal | B |
| PXD057183 | theirs | Intima/media as organism part, and patient 5 has Crohn's disease (paper Table 2), which ours omits | A |
| PXD061932 | ours | Dose in its own column, genotype, age; theirs merges dose into treatment and has no biological replicate | C |
| PXD062965 | ours (slight) | Instrument HDMS vs MS and deposited file names; theirs is better on one field (ours writes disease "not applicable" for the KO mice) | C |
| PXD066261 | unclear | Theirs treats LQ A10_1/A10_2 and C10_1/C10_2 as two injections of one animal (ours: separate animals, matching n=3); raw SampleIDs do not settle it | B |
| PXD069437 | ours | Theirs main has 3 run-level rows with wrong mods (phospho, acetyl) and no sample data; theirs sandbox 261-row draft is identical to ours in shared columns | A |
| PXD069488 | ours | Isolation width 26 Th from analysis.tdf (theirs 27 from methods text), age; theirs adds a sex factor | B |
| PXD069663 | theirs | 2135/2131 are LUEi013-A/LUEi012-A (Cellosaurus synonyms iPS-L-2135/2131, male, Luebeck); ours left accession and sex "not available" | A |
| PXD069672 | theirs | Ours omits 29 of 189 runs; authors' GitHub CoIPmeta_data.xlsx + CoIP_analysis.R and 188-column pg_matrix resolve them. Ours is better on CON14 (FTD/MND) / CON15 (dementia), which theirs calls normal | A |
| PXD070255 | ours | Sampling time/treatment/age/alkylation structured; theirs has no biological replicate column | C |
| PXD073417 | ours | Theirs main (auto pipeline) lacks genotype for most timsTOF rows. Open for both: Orbitrap group 7/9 genotype orientation is derived, not stated (theirs sandbox is BLOCKED on it) | B |

## Recurring error patterns

Theirs
- Automated `main` entries (pride-scp: PXD027864, PXD046189, PXD069437, PXD073417): run_NNNN sources, missing genotype/factor/group, wrong acquisition method or mods, "not available" for facts in the record.
- Design assignment errors in PR drafts: swapped experiments (PXD021137), dropped genotype factor (PXD009166).
- comment[data file] differs from deposited names in the PR batch (.zip dropped; PXD054341/062965/054488 use inner folder names), with no file uri.
- No biological replicate column in several (PXD023866, PXD061932, PXD070255); generic PXDnnn-Sample-N source names.
- Paper value preferred over raw-file value (PXD069488, PXD054341 instrument); PRIDE modification tag copied where impossible (PXD005119).

Ours
- Too conservative where a second source or elimination settles it: PXD023866 (FTD rows), PXD069663 (cell line synonym lookup), PXD069672 (authors' code repository not consulted, 29 runs dropped), PXD054777 (mods left "not available").
- Missed sample-level detail that is in the paper: comorbidity and layer-level organism part (PXD057183), pooling flag (PXD054777).
- Minor: disease "not applicable" for knockout mice (PXD062965).
- One derived assignment still unsupported by an explicit statement (PXD073417 groups 7/9).

## Worth fixing in ours
PXD023866 (rows for LP_test_5/6), PXD069663 (cell line, accession, sex), PXD069672 (add 29 runs), PXD057183 (Crohn's disease, organism part), PXD054777 (mods, pooling), PXD062965 (disease), PXD073417 (groups 7/9).
