# PXD004531: cyclin F (CCNF, ALS/FTD) phosphorylation

Status: BLOCKED (no SDRF written).

## Blocker
The cell line, and so the organism, of most runs is not documented.
- The paper (PMC5666078) says the immunoprecipitations were from transfected HEK293 (human) or Neuro-2a (mouse) cells. Table 1 pools both; Figure 2 names HEK293 for the Ser621 spectra but no file.
- Only 150414_HEK_* and 150414_N2A_* name the line in the file name.
- The 150108_AL_*, 150202_AL_*, 150304_AspN_*, 150320_CCNF_* and mCherry runs (140725, 140912) have no sample sheet, and the raw paths in the .msf files name no line. The two supplementary figures are immunoblots.
- organism is required and cannot be "not available". PRIDE lists only Homo sapiens, which is wrong for some runs: the deposited searches of 140725 and 140912 are against mouse, and identify mouse-only peptides.
Peptide species counts from the .msf files (work/species.log, partial) give hints for some runs and are mixed for the 150304 set. A cell line assigned from search results would be a reconstruction, not evidence.

## Would unblock
A submitter table of raw file -> cell line (HEK293 / Neuro-2a), construct (WT / S621G / empty), protease, enrichment (TiO2 / flow-through / phosphatase) and replicate.

## Notes for a later annotation
- Proteases per the .msf files: trypsin for 140725, 140912 and 150202_*_Trypsin, Asp-N for the others.
- Raw headers disagree with the paper on collision energy (CID 30, not 35, in the 140725/140912 files).
- The set also has synthetic peptide and casein runs.
