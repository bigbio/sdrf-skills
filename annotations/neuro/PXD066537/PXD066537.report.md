# PXD066537 - mouse dentate gyrus after temporal interference stimulation

Status: BLOCKED (no SDRF written)

## Why
The study compares theta-band TI stimulation with sham in the ipsilateral dentate gyrus of APP NL-G-F mice, but no source says which deposited run belongs to which group.

Sources exhausted:
- PRIDE record and file list: one 17 GB zip of 12 Bruker .d folders plus report.pg_matrix.tsv.
- pg_matrix column headers: run paths only.
- SampleInfo.xml of all 12 .d folders: SampleID DRIX086_<n>, no group.
- Paper (PMC13334665) and supplement docx, Figure S8: sample IDs only, one "DRIX_" condition.
- Zenodo 10.5281/zenodo.15747448: the proteomics script reads DRIX086_impute_RawData.csv with Sham/Theta columns, but that file is not included; the cohort sheets cover other animals.
- GEO GSE300971 (public record) describes only the rat NPC RNA-seq. The reviewer token printed in the paper was not used.

## Also found
- The zip holds sample 41 and no sample 47; the pg_matrix and Figure S8 have 47 and no 41.
- The pg_matrix was made from re-injections (run numbers 8484-8495, folder "Reinj"); the zip holds runs 8402-8413.
- PRIDE lists the organism as Homo sapiens; the paper used mice.

## What would unblock it
A table from the submitters (S. Peressotti / N. Grossman) giving, for each DRIX086 sample: group (theta or sham), animal, sex; plus an explanation of sample 41 versus 47 and, if possible, the re-injection raw files.
