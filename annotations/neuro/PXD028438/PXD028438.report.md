# PXD028438: BLOCKED (no sample-to-condition map)

Extracellular vesicles from human cerebral organoids, neural progenitors, neurons and astrocytes; neuro-related.
Not previously annotated (annotated.sh printed nothing). No SDRF written.

## What is known
- 100 timsTOF Pro DDA-PASEF runs (.d.zip), named Sample01, Sample03 to Sample34 with three injections each (one extra run).
- The deposited proteinGroups(1).txt columns are only "01_1" ... "34_3".
- SampleInfo.xml of the one run inspected (Sample01) has no sample description.
- No mqpar.xml, sample sheet or experimental design file is deposited.
- PMID 37205765 (Sci Adv, text and supplement) reports CTRL vs E370K organoid EVs and gives no sample codes.
- PMID 39302835 (Cell Rep 2024, cell types and time points) may be the matching paper; its text and supplement could not be
  retrieved (not in PMC, publisher returned 403), nor could its bioRxiv preprint 10.1101/2023.06.27.546646 (429/500).

## What would unblock it
A table giving, for each of Sample01 and Sample03-34, the cell type or organoid, time point, cell line and genotype
(from the authors, or from the Cell Reports supplement if it lists these codes).
An SDRF must also state that the material is extracellular vesicles.
