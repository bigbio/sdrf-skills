# PXD057707 annotation report

Status: BLOCKED. No SDRF, evidence manifest or provenance record was written.

## Blocker: 18 LH23 (lysosomal immunoprecipitation) files cannot be mapped
- Files 20230915_LH-HL23_1-12 and 19-24.
- The paper describes TRPML1-3xHA LysoIP versus untreated HEK293T, lysate and LysoIP, on two occasions, but names no run numbers.
- sample_description.xlsx (sheet LH23) lists only 1-3, 7-9, 19-20 and 22-24, labelled "TRPML-1" to "TRPML-4", which contradicts the paper (only TRPML1 was used). Files 4-6 and 10-12 are not listed.
- The DIA-NN log, LH23_LysoIP.xlsx (also supplement mmc10) and raw headers carry run numbers only. Assigning groups from counts or results would be inference.

## Also open
- LH14 whole proteome: 20230615_LH14_SP3_U-c1..c3 and Y-p1..p3 are not in the sample description or search. "U" may mean untransfected (the paper's "untreated (UT)"), but no source says so.
- LH18: sample_description calls files 12-17 "HEK293T" SELENOO/FICD knockouts; the paper and the general sheet say Hap1.
- LH14 enrichment: deposited runs are dated 20230615; the description and search use 20230405 names (a different repetition). The 20230615 names follow the same condition codes as the whole-proteome runs.
- Neuro relevance is indirect: all mass spectrometry samples are HEK293T, Hap1 or Cal-1 cells; the Parkinson neuron work has no MS files.

## What would unblock
A run table from the authors (or a corrected LH23 sheet) giving, for each LH23 file number: untreated or TRPML1-3xHA, lysate or LysoIP, and the occasion. The meaning of the LH14 "U" runs would be needed too.

## Usable for the next attempt
- LH5, LH7, LH16, LH21, LH40 and LH45 appear mappable from sample_description.xlsx, the FragPipe manifests in LH5 search zips, DIA-NN logs and result workbooks (LH40 files 22-24 are FICD KO + monensin, DMSO, by the LH40_enrichment sheet grouping 19-24).
- The listed LH65 experiment has no raw files in the deposit.
- Raw headers seen (LH23, LH14 runs): Orbitrap Eclipse, method 20220701_DIA_standard_short.meth.
