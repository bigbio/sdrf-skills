# PXD039193 (PFF-inoculated mouse forebrain with low-dose LPS)

Status: BLOCKED (no SDRF written)

## Why
No source assigns the sample numbers in the raw file names (20220417_RRJ_Bio_LTD_AL_<n>_<01-03>.raw) to the four groups
(PFF+saline n=12, PFF+LPS n=11, PBS+saline n=9, PBS+LPS n=8).
The deposit holds 41 sample numbers (1-45 without 7, 22, 23, 24) with three runs each, while the groups add up to 40 mice.

## Sources read
PRIDE record and file list (raw files only), article abstract, supplementary files A-C (mmc1.docx, mmc2.docx, mmc3.xlsx from
ars.els-cdn.com, PII S1044743124000162), raw headers of two files (no group information). The article main text was not
read: ScienceDirect returned 403 and Europe PMC has no open full text. No bioRxiv preprint was found.

## What would unblock it
A table of AL sample number to mouse and group from the authors (Aznar lab), including which 41st sample is extra, or a
deposited MaxQuant experimentalDesign/proteinGroups file with group names.

## Other facts for a later run
Q Exactive Plus, top 20 DDA, NCE 30, trypsin, TCEP and chloroacetamide, three technical injections per sample
(supplement B says triplicates; the PRIDE protocol says duplicates).
