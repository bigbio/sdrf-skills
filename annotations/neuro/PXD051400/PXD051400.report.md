# PXD051400 - BLOCKED (no TMT channel-to-treatment map)

Neuro relevance: nervous tissue only (mouse brain membrane proteome used for FP-biotin activity-based protein profiling in a chemistry study of benzene isosteres; no neuro disease). Paper: Nature 2024, 10.1038/s41586-024-07865-4 (PMC11878547).

Deposit: 6 raw files (URB597, (S,R)-33 "096SS" and (R,S)-33 "096RR", each B1T1 and B1T2), 3 PD .msf. No match found in sdrf-annotated-datasets.

Why blocked: the PRIDE protocol gives DMSO plus 10 nM, 100 nM, 1, 5 and 10 uM and ratios against DMSO, but no source read says which TMT channel carries which. The protocol also lists TMT6plex.
- The paper body does not give it; it refers to the Supplementary Information.
- The Supplementary Information could not be retrieved: static-content.springer.com 503, Europe PMC supplementaryFiles "Connection refused", PMC open-access bucket holds no supplement files for PMC11878547, the PMC download page answers with a browser check.
- The last 16 MB of one .msf (072223_MBM_URB597_TMT_B1T1.msf) holds the processing workflow only; the full 2.1 GB files were not read (download kept failing).
- Assigning channels by concentration order or from the dose response would be a guess.

What would unblock: the Supplementary Information (proteomics section / tables), or the .msf quantification method with named samples.
