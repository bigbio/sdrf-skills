# PXD068312 - BLOCKED (no sourced channel/sample map)

Study: proteomics of microdissected hippocampus, temporal neocortex and white matter from temporal lobe epilepsy (hippocampal sclerosis type 1) patients and post-mortem controls (Auer et al. 2026, Front Mol Neurosci, PMC12963051). Neuro-related; not already annotated.

## Why no SDRF was built
Two TMTpro pools (60 raw files, 30 fractions each). The deposited Proteome Discoverer exports (`..._Proteins.txt`, `..._Peptides.xlsx`) give channel to sample number for each pool (for example `F2: 133C, Sample, 1`; 126 = Norm Mix; 135N = Empty), but sample numbers 1-32 are not linked anywhere to a patient, region or disease group.
- Paper Tables 1 and 2 list 4 TLE patients x 3 regions and 4 controls (hippocampus 4, neocortex 3, white matter 4), 23 analysed samples plus 1 excluded neocortex control, with no sample numbers.
- The exports hold 32 sample channels, so at least 8 channels are not described in the paper at all.
- Supplement (Data_Sheet_1.docx: statistics and pathway tables only), PRIDE record and channel-evidence bundle contain no key; the paper links no code or data repository. The Proteins.xlsx export was not read (same Proteome Discoverer result as Proteins.txt).

## What would unblock it
A table from the authors (Sophia Auer, corresponding lab) mapping Sample 1-32 to Ctrl/TLE ID and brain region, and saying what the 8 or more extra channels are.

## Notes for a later build
Orbitrap Eclipse, SPS-MS3 with FAIMS (CV -50/-70), LysC + trypsin, TMT reagent reads as TMTpro 18-plex channel set (134C and 135N present) although the paper says 16plex; this should be checked too.
