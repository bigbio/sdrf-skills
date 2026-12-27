# PXD000552: BLOCKED

Study: iTRAQ 4plex comparison of cortical synaptosomes from juvenile (3 week) and adult (8 week) mice, four pools of 4 animals, SCX fractionated, LTQ Orbitrap Velos (Moczulska et al., J Proteome Res 2014, PMID 25157418). On topic.
Deposit: 99 RAW fractions, one PD 1.x search (.msf, 8.4 GB). No SDRF was built.

## Why blocked
No source read states which iTRAQ channel (114-117) holds which pool (juvenile 1, juvenile 2, adult 1, adult 2).

Sources read:
- PRIDE record (protocols "Not available") and file list; PubMed abstract (full text not in PMC or Europe PMC).
- Author submitted version on Zenodo (record 3425460): removed by take-down (HTTP 410). ACS article is closed access.
- Supplement pr500456t_si_001.xlsx: ratios named adult1/young1, adult2/young2, young2/young1, adult2/adult1, with no channel numbers.
- Supplement si_002 (same size as the deposited PD result xlsx; first rows read from the deposit copy): columns 115/114, 116/114, 117/115, 117/116, with no sample names.
- Deposited .msf (first and last 16 MB): quantification method defines ratios between channels 114-117, with no sample names.

The channel map could probably be reconstructed by matching the values of the labelled ratios (si_001) to the channel ratios (deposit). That is reconstruction, so it was not used.

## What would unblock
The paper's Methods section (iTRAQ labelling paragraph) or a statement by the authors (Mechtler lab, IMP Vienna) giving the pool in each of channels 114, 115, 116 and 117. A curator may also decide that exact value identity between si_001 and the deposited table is acceptable.

## Notes for a later annotation
Fixed Methylthio (C) and iTRAQ4plex (N-term, K) appear in the deposited PSM table; read the full variable modification list from the .msf. File suffixes give SCX fraction numbers, including pooled ranges (e.g. 102-105) and `130b` / `30_50proc` variants.
