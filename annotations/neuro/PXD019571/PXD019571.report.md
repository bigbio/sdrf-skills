# PXD019571 - BLOCKED (no channel-to-sample map)

Study: brain-metastatic PC9 lung adenocarcinoma subpopulations (PC9-BrM1/2/3) versus parental PC9; TMT proteomics
(Liu et al., Clin Transl Med 2021, PMID 34586745, PMC8473645). Neuro-related (brain metastasis cell models).
27 raw files: three TMT sets (K9167TQ01-03), nine fractions each.

## Why blocked
No source says which reporter channel holds which cell line, or what each of the three sets is.
Checked: PRIDE record and file list; article full text; supplement CTM2-11-e517-s001.docx (PMC open-access bucket);
the deposited MaxQuant archives K9167TQ01-03_txt.zip (parameters.txt, summary.txt, proteinGroups.txt header read
by HTTP range). proteinGroups.txt carries unnamed "Reporter intensity 0-3" columns (four channels per set), summary.txt
has an empty "Labels0" field and no experiment names. The protocol says TMT-6plex but only four reporter columns exist,
so even the mass tags used are unstated.

Also inconsistent: the protocol says 18 fractions, the deposit has nine per set.

## What would unblock
The authors' TMT channel assignment (tag to cell line and replicate, per set K9167TQ01-03), for example the
service provider's (Jingjie PTM Biolabs) sample sheet.

Curated-corpus check: annotated.sh printed nothing; the two raw names tried elsewhere gave no duplicate hit.
