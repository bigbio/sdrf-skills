# PXD064632: plasma membrane remodeling in GM2 gangliosidoses (i3Neurons)

Status: BLOCKED. No SDRF written: no source assigns TMTpro channels to samples.

What is known
- 84 raw files in four TMT experiments, named by type and set: PMP (plasma membrane profiling) and WCL (whole cell) x 0222 and 0624. Which set is 14 dpi and which is 28 dpi is not stated by file name in the paper.
- The paper (PMC12251256) describes SCRM, HEXA-1/2, HEXB-1/2 (14 dpi) and SCRM, HEXA, GLB1 (28 dpi) CRISPRi i3Neuron lines, triplicates, TMTpro.

Sources read for a channel map (none has one)
- Paper Methods, Results and figure legends; supplementary S1-S7 tables, S1 Data (s014) workbook and the first page of the response letter (s015, searched for TMT/channel terms).
- The four deposited Proteome Discoverer protein tables: columns are bare reporter channels (126-134C), with no sample or group labels. The 0624 sets use different channel subsets.
- Cambridge repository (10.17863/CAM.118836): file list only (S1_Data, images, README, supplement zip). README and zip downloads failed with HTTP 500.
- `sdrf-tools channel-evidence` failed (Europe PMC HTTP 500, two tries).

Matching the S1 Data statistics back to channel abundances would be reconstruction, not evidence, and was not attempted.

What would unblock it: the authors' channel-to-sample table for all four TMT sets (or the Proteome Discoverer study definition / .pdResult with sample groups).
