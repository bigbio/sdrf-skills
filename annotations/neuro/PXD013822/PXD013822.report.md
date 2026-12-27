# PXD013822 - sheep hypothalamus, prolificacy (TMT)

Status: BLOCKED. No SDRF written.

## Reason
No source gives which TMT channel holds which of the 12 animals (PF, PL, MF, ML, 3 each), or how they are split over the three sets (P17702_B_1, B_2, B_3, 10 fractions each).

## Sources tried
- PRIDE record: group sizes and "TMT" only. Its listed reference is an unrelated paper.
- Paper: Zhang et al., Proteomics 2019, 10.1002/pmic.201900118 (PMID 31136077). No PMC full text; the abstract only was read. Supplement not retrieved.
- P17702.pep.xml (first 3 MB): "TMTe 6plex (Custom)", static TMT6plex on K and N-term; no sample names seen.
- 20170112_DDA.sld: run names P17702_B_n_Fm only.
- P17702_B_1_F9.msf (last 16 MB): no readable quantification labels.
- fetch of the full record failed repeatedly (Europe PMC HTTP 500).

## Would unblock
The channel-to-sample table for each of the three sets (paper supplement or authors).
