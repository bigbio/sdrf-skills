# PXD013469: BLOCKED (meaning of the run groups is not stated in any source read)

Study: Marx et al. 2025, Nucleic Acids Research 53:gkaf178, doi:10.1093/nar/gkaf178 (ATR deletion in mouse embryonic fibroblasts, pMEFs).
Scope note: the proteomics is on pMEFs, not neural tissue; the link to neuroscience is the paper's ATR-Seckel / forebrain-neuron part.

No SDRF was built. The deposit has 8 DDA and 17 DIA Thermo raw files (Orbitrap Fusion Lumos) named `170303_CM_{DDA,DIA}_<line>-<n>.raw`.
No source read says which run is ATR wild type or ATR-iKO (or which day after 4-OHT).

What was found:
- The deposited Spectronaut experiment (.sne) stores a condition setup. The two condition records read carry bare numbers as labels
  (run 12-2 section: condition "2"; run 17-5 section: condition "7"), not genotype or treatment names.
- The column order of the deposited peptide report suggests 8 groups over 34 samples, of which the deposited DIA runs cover four. Group membership
  from column order, and genotype from the direction of the results, are inferences and were not used.
- MaxQuant summary.txt (in combined.zip) gives experiment = the same `<line>-<n>` codes.
- The paper states three ATR-wild type and three ATR-iKO cell lines, without codes. Its two supplementary PDFs were text-searched for proteomics
  and sample-code terms; no code table was found.

Sources not fully read: the 6 GB .sne was scanned for run-condition keys and partly decoded; the Spectronaut .kit library was not decoded.

Technical values, if unblocked (from deposited parameters): Trypsin/P (MaxQuant) after Lys-C + trypsin digestion; Carbamidomethyl (C) fixed;
Oxidation (M) and Acetyl (protein N-term) variable; MaxQuant 1.5.3.30.

To unblock: a table from the submitters mapping each `<line>-<n>` code to genotype, 4-OHT or mock treatment and days post treatment.
