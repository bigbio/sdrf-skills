# PXD059980 - BLOCKED (treatment of the deposited runs is not stated)

"Phosphoproteomic analysis of hypothalamic GT1-7 neurons" treated with Raptin or PBS (Xie et al. 2025, Cell Res, doi:10.1038/s41422-025-01078-8). On topic (hypothalamic neuron cell line). No SDRF was built.

## What blocks it
The eight runs are named A1-A4 and B1-B4. No source says which group is Raptin and which is PBS. The study compares only these two groups, so the factor value cannot be written. Inferring it from the direction of phosphosite changes is not evidence.

## Sources read
- PRIDE record and file list.
- Paper full text (PMC11909135) and all 13 supplementary PDFs: no run or letter codes.
- `txt.7z`: Spectronaut directDIA setup file. It lists 12 runs (A1-A4, B1-B4, C1-C4) with `Condition` equal to the run code, so it carries no treatment. C1-C4 are not deposited here, and what they are is not stated.
- `SampleInfo.xml` inside the A1, A4 and B1 `.d` archives: sample ID only, empty Description.
- PRIDE PXD059981 (sibling): hypothalamus of sleep-fragmented mice, a different experiment.

## Record errors found
- The paper's MS section describes TMT on a Q-Exactive with Proteome Discoverer (the text of the other experiment), and the PRIDE data-processing text repeats it. The deposit is label-free directDIA on a timsTOF (Spectronaut 17.5).

## Search settings (from DIA_result.setup.txt, for a later attempt)
Mus musculus UniProt fasta 2023-01-03; Trypsin/P, 2 missed cleavages; fixed Carbamidomethyl (C); variable Acetyl (Protein N-term), Oxidation (M), Phospho (STY).

## To unblock
The submitter's statement of which of the A and B runs are Raptin-treated and which are PBS controls.
