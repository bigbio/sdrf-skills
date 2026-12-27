# PXD027869: BLOCKED

Proteomics of cortical small vessels, MYPT1 smooth-muscle knockout and control mice, sham or MCAO (ischemic stroke); Meng et al., iScience 2021, doi 10.1016/j.isci.2021.103047. On topic.

## Why blocked
Reporter-ion isobaric quantification with no published channel-to-sample map.
- 14 RAW files (S9370TQ_1..14) are high-pH fractions of one set (evidence/search/summary.txt: fractions 1-14, MS2 reporter).
- proteinGroups.txt in search.zip has four unnamed reporter channels (Reporter intensity 0-3).
- The paper says "TMT kit/iTRAQ kit": the reagent is not identified.
- The paper names four groups (WT sham, MYPT1SMKO sham, WT MCAO 1 d, MYPT1SMKO MCAO 1 d) and shows only ratios (Fig 5A). Assigning channels from ratio directions would be inference, which is not allowed.

## Sources checked
PRIDE record and file list; full text (Europe PMC); supplement mmc1.pdf (PMC open-access bucket; only figures and primer table S1); search.zip (parameters.txt, summary.txt, proteinGroups header); Figure 5. No code or data repository is linked for proteomics. `sdrf-tools channel-evidence` failed (Europe PMC HTTP 500).

## Unblock
From the submitters: the reagent kit (iTRAQ 4plex or TMT) and the sample behind each of the four reporter channels.
