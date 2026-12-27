# PXD013408 - BLOCKED

Study: DAOY medulloblastoma cells treated with SAG, vismodegib, DMSO or EGF for 5 or 15 min, two TMT10 sets
(Scheidt et al. 2020, PMC7310537). Medulloblastoma is a CNS tumour, so the study is in scope.

## What is known
TMT channel map (Table 1, same for both time sets): 126, 127N, 127C DMSO; 128N, 128C, 129N SAG;
129C, 130N, 130C vismodegib; 131 pool of EGF 5 and 15 min.

## Why blocked
No source read assigns the 65 deposited raw files to the 5 min or the 15 min set.
- Raw headers (instrument, method, date) separate acquisition blocks (high-pH: 03904-03924 and 03950-03970;
  HILIC: 12 files on QExactiveHF02 and 13 on qExHF01) but name no time point.
- The per-time-point mzTab files give the run location only as "mergedConsensusXMLFile".
- The KNIME workflows (myExperiment 5113-5116) returned HTTP 403 (bot check), not bypassed.
Block order is not evidence, and matching spectra to the mzTab files would be reconstruction. Not done.

## What would unblock
The authors' run list, or the input file lists of the deposited KNIME workflows.

No SDRF, evidence manifest or provenance record was written.
