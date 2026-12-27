# PXD021582 - BLOCKED (no sourced TMT channel to sample map)

Study (on topic): TWEAK/Fn14 signaling and synaptic function, mouse hippocampal slices (Nagy et al., PNAS 2021, PMID 33526652, doi:10.1073/pnas.2001679118). Not found in sdrf-annotated-datasets (checked with annotated.sh; no raw file name hit).

## What the record supports
- 24 RAW files: 6 TMT6 plexes (TMTn1-n6) x 4 high-pH fractions; Q Exactive HF; DDA; phosphopeptide IMAC enrichment.
- Each plex holds one replicate of each of six groups: WT and Fn14KO, each with Fc-TWEAK, CNQX or control (PRIDE sample processing protocol). Male mice, 6-8 weeks.

## What is missing
Which TMT channel carries which of the six groups. The protocol only says "differentiated mass tag".

## Sources checked
- PRIDE record and file list.
- MaxQuantResult_20171109-032830.zip (deposited): parameters.txt and summary.txt give no channel names or conditions; the proteinGroups.txt header uses channel indices 0-5 only; no design or annotation file in the archive.
- RAW header of the first file: no sample or channel information.
- Paper: PMC8017933 page (main text); PMC XML carries no full text.
- SI Appendix: NOT READ. PNAS returned HTTP 403, PMC showed a download bot check, Europe PMC supplementaryFiles returned errors.
- No code or data repository linked in the PRIDE record.

## Would unblock
The SI Appendix (Materials and Methods, or Fig. S2 workflow) if it states the channel assignment, or the submitters' channel table.
