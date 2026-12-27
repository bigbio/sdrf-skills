# PXD040225 annotation report

Status: BLOCKED. No SDRF was built.

The study is neuro-related (retina and brain of Alzheimer's disease and cognitively normal donors; PMID 36773106, PMC10020290). It was not found in sdrf-annotated-datasets, its open pull requests or claims, and the sampled raw file names match no SDRF in the local clone.

## Why blocked

The experiment is 8 TMT10plex sets (retina, hippocampus, cerebellum, temporal cortex; 2 sets each), 17 high-pH fractions per set (144 raw files, including reruns). No source assigns a donor or group to any TMT channel.

## Sources read

- PRIDE record and file list: protocol gives only the sample numbers (7 AD and 7 NC retinas; 10 AD and 8 NC donors per brain region).
- Article full text (Europe PMC XML): the TMT labelling section gives no channel layout and no reference or pool channel.
- Supplement 401_2023_2548_MOESM1_ESM.pdf: Table 2 lists the 18 brain donors used for MS, with no channel, set or donor-to-tissue column; Tables 4-11 give group means only. The retina donors used for MS are not identified.
- Deposited Proteome Discoverer protein tables (header rows): every channel is labelled "Sample"; no group, donor or control annotation. The ratio denominators (130C, 130N, 131) differ between tables and no source says what those channels held.
- 200715_P90072_HPC_TMT1_HpH__Proteins.txt is not a protein table but a PRIDE submission summary (file list, no sample map).
- `sdrf-tools channel-evidence` gathered only the paper and the record. No code or data repository is linked.

## What would unblock it

A table from the authors (corresponding author: Maya Koronyo-Hamaoui) giving, for each of the 8 TMT10plex sets, the donor (or pool) in each channel, and the retina donor list.
