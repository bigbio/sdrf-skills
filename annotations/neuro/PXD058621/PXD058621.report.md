# PXD058621 annotation report

Status: BLOCKED (no SDRF built).

- Study: cerebral malaria vs uncomplicated malaria, serum, Mali children (Sobota 2025, Nat Commun, PMC12086225). Neuro-related: on topic.
- Deposit: 108 raw files Sample_01 to Sample_108 (Orbitrap Fusion, DIA), analysed in triplicate.

Why blocked: no source maps Sample_NN to a participant, group or replicate.
The paper reports 14 matched CM/control pairs (28 participants, 84 runs in triplicate), which does not match 108 runs.

Searched: PRIDE record and file list (no design file); paper Methods/Results/Data availability; Supplementary Information, Supplementary Data 1-3, Source Data, Reporting Summary, peer review file; DIA-NN precursor matrix REC2202.pr_matrix.tsv (columns are only Sample_NN); raw file headers (sample name is the file name); MassIVE MSV000096913 record (metabolomics; its file listing was not retrievable over FTP).

Would unblock: a sheet from the authors mapping Sample_01..108 to participant ID, group (CM / control), replicate, and what the runs beyond the 28 paired participants are.

Note: the raw header method is a 130-min Fusion DIA method, while the paper describes a 64-min gradient.
