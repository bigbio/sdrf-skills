# PXD023091 - PMP22 interactome (Charcot-Marie-Tooth disease)

Status: BLOCKED. No SDRF written. On topic (PMP22 peripheral neuropathy; HEK293 cells).

## Reason
The paper states six biological replicates each of Mock, WT, N41Q and L16P across four TMT 6-plex MudPIT
experiments, but no source says which channel (126-131) holds which construct in which experiment.

## Sources read
- PRIDE record and file list (28 files: 4 experiments x 6 MudPIT steps, 4 .msf files).
- Article PMC8191293 text, mmc1.pdf (supplementary figures), mmc2.xlsx (interactor lists for WT, N41Q, L16P;
  no channel or batch columns), mmc3.xlsx (sgRNA and antibodies). The text cites Table S1 for the batch layout;
  mmc2.xlsx does not contain it.
- Last 20 MB of two .msf files (R1 and Exp03-52): TMTsixplex quantification method with channel masses, no
  sample names. The other two .msf files were not read.
- No code or data repository is linked.

## What would unblock it
A channel-to-construct table for the four experiments (20181214, 20190206_R1, 20190207_R2, Exp03-52), from the
authors, a PD study file (.pdStudy/.pdResult) or the thesis of the first author.
