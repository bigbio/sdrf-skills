# PXD019015 report

Status: BLOCKED (no SDRF built). Step 0.5: no existing annotation, PR or claim.

Study: phosphoproteomics (Fe-IMAC, label-free) of human adipose stem cells (ASC, NT3-stimulated vs unstimulated) and chick E10 DRG explants under CM-NT3-ASC, CM-ASC, NT3 and growth medium (Cells 2020, PMC full text read). 21 RAW: 001-006_ASC_PO4_D20 and 001-015_ChickPO4_PO4_D20.

What was read: PRIDE record and file list, the full paper, deposited Progenesis mzTab header (no run-to-condition information).

Why blocked: the paper gives conditions in triplicate (ASC 2 groups x 3 = 6 files, which fits; DRG 4 conditions x 3 = 12) but there are 15 Chick files, and no source maps file numbers to conditions or says what the extra three are. The ASC groups also cannot be assigned to numbers 001-006 from the names alone. The instrument is also disputed (PRIDE: Orbitrap Fusion and Q Exactive; paper: Orbitrap Lumos). Assigning conditions by file order is an invented map.

Would unblock: the supplementary tables (S1/S2, run labels) or the SafeQuant/Progenesis sample sheet with run-to-condition mapping, and raw-file headers for the instrument. Not written: samples.tsv, manifest, provenance. Search settings read from the paper: carbamidomethyl C fixed; oxidation M, phospho STY variable; 10 ppm / 0.02 Da.
