# PXD027187 - ATR inhibition in neuroblastoma cell lines, TMT proteomics

Status: BLOCKED. No SDRF written.

80 deposited raw files, in four groups identified from their raw-file headers:

| runs | header sample name | method | sample map |
|---|---|---|---|
| Lumos_200306_07-26 | 3367 TMT | TMT11 MS3 | complete: PD result 3367 study design (126 ref, 127N-131 = ctl/24h/48h replicates) |
| Lumos_200518_05-24 | 3403 TMT | TMT11 MS3 | complete: PD result 3403, same layout |
| Lumos_201014_23-42 | 4082 Total TMTpro | TMTpro16 MS3 | channels map only to the opaque labels S01-S16 (PD result 4082, a phospho search of other runs) |
| Lumos_210108_05-24 | 4082 enrich Phospho prior TMT11 | TMT11 MS2 | none found |

The phosphopeptide runs searched in 4082 (Lumos_201014_48-57) are not in the deposit. The supplementary phosphoproteome table has only 7 columns (6h_BAY_Sync_1-4, 6h_DMSO_Sync_1-3).
The authors' repository (github.com/CCGGlab/ATR, data/ATR_data.RData, object sample_info_prot; Zenodo 10.5281/zenodo.5594083) states that set 3367 is CLB-GE and set 3403 is CLB-BAR. For 4082 it gives S9-S12 = CLB-BAR, synchronised, BAY 6 h and S13-S16 = DMSO 6 h; S1-S8 are not listed.

Checked: PRIDE record, article, supplementary datasets 1-4 and information PDF, study designs of the three deposited pdResult files, headers of six raw files. Also checked: that repository.

To unblock: submitter's channel-to-sample sheet for S01-S08 of the TMTpro set and for the 210108 TMT11 runs. An SDRF restricted to the 40 TMT10 runs would be possible if a partial annotation is accepted.
