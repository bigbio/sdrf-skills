# PXD061152 annotation report

Status: BLOCKED (no SDRF built).

Neuro relevance: yes (sciatic nerve injury neuropathy model; samples are inguinal white adipose tissue).

The deposit has 16 Waters raw files named <n>_AdiposoFASP_<date>[_B|_C] with n = 1, 2, 5, 6 (four runs each).
The paper (doi:10.3389/fpain.2025.1655712) describes four groups (male/female, baseline/day 7 after CCI), but nothing
says which number is which group.

Sources checked without a mapping: PRIDE record and file list; paper full text; Europe PMC supplementary files
(Datasheet1.xlsx uses group labels such as F_Aged_BL but no file names; Table1-5.docx); head and tail of the mzid;
start of the derived mgf (titles carry only run names); _HEADER.TXT of the raw files read (sample description is the
generic '300ngsamplee 300 fmoli Eno'; not every header returned over the network).

Also unresolved: the paper states three technical replicates in one place and four in another, and '3 mice per pool x 3
replications' does not obviously fit 16 files.

To unblock: a statement from the submitters (or a Progenesis experiment design export) mapping file prefixes 1, 2, 5, 6
to sex and time point.
