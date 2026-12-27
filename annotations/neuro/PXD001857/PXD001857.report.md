# PXD001857 (Perera et al. 2015, Cell Reports, doi:10.1016/j.celrep.2015.03.020) - BLOCKED

Neuro-related: yes (TET3/REST in mouse retina). No SDRF was built.

## Why
29 RAW files sit inside one archive, `MSDatenRaw.zip`. 14 are label-free and could be mapped; 15 are TMT 2-plex
or of unknown labelling, and the channel-to-sample map of most of them is not stated anywhere that could be read.

| runs | files | state |
|---|---|---|
| retina day 13 / day 21, label-free | `Mouse day 13_Replicate1-4`, `Mouse day 21_Replicate1-4` | mappable |
| HEK293T nuclear extracts, label-free | `GFP-Tet3_Replicate1-3`, `GFP_Replicate1-3` (original names `AFK_Tet3_N_*`, `AFK_GFP_N_*`) | mappable |
| co-IPs named with channels | `input126_gfp127`, `input126_nsd127` | channels given by the file name only |
| endogenous TET3 co-IP | `IP_arshan_TET3_126`, `IP_arshan_TET3_127` | name suggests the channel of the IP; the control is not identified |
| retina pull-down label swap | `retina_F`, `retina_R` | which channel is the pull-down, and which pull-down, not stated |
| histone H3 label swap | `TET3-NSD3_forward1-3`, `TET3-NSD3_reverse1-3` | which channel is which sample, and what the control is, not stated |
| others | `GFP_IP`, `NSD3_IP`, `NSD3_IP_140801075211`, `REST_IP`, `GFP_controlinteractom_digest` | content and labelling not stated; `NSD3_IP_140801075211` and `REST_IP` were acquired with a wash-blank method |

The supplement says sample and control were labelled with TMT126/127 and swapped in a second experiment, but does not
say which experiment is "forward". The deposited pep.xml files refer to `input127_gfp126`, `input127_nsd126`,
`input126_rest127` and `input127_rest126` acquisitions that are not in the deposit. No map was inferred from results.

## Sources used
PRIDE record and file list; the zip central directory and the first part of each RAW file (original name, method);
all deposited pep.xml, `Workflow.xml` and MaxQuant `proteinGroups` headers; the supplement
(`mmc1.pdf`: Supplemental Experimental Procedures; `mmc2-4.xlsx`). The main article could not be read
(publisher returned 403, no PMC copy); only its abstract.

## What would unblock it
From the authors or the main text of the paper: for every TMT run, which sample was in 126 and which in 127
(including the identity of each control), and what `GFP_IP`, `NSD3_IP`, `REST_IP` and
`GFP_controlinteractom_digest` contain.

## Notes for a later annotation
Organism: Mus musculus for retina; the transfected-cell runs are human HEK293T (supplement), which the PRIDE record
omits. The deposited Sequest workflow used 20 ppm / 0.4 Da, the Methods say 10 ppm / 0.5 Da.
