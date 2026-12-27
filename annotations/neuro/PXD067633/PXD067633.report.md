# PXD067633 - human dACC, schizophrenia vs control, TMTpro (BLOCKED)

No SDRF built. There is no public map from plex/TMT channel to subject (or case/control status).

Sources exhausted: PRIDE record and file list (192 raw, 8 plexes x 24 fractions; mzML/mzid only otherwise); paper PMC13598158 (PNAS 2026); SI Appendix PDF; Dataset S01 (isoform results only); GitHub testalorenzo/PAQu (input files such as meta_peptide.csv are not included); first 600 kB of one mzid (no sample information); Europe PMC search for an earlier publication of the cohort by the same lab.

Known: 56 schizophrenia + 56 matched controls; TMTpro; SI says channels 126-133N carry samples and 134C-135N pooled controls; the paper also says 14 samples per plex (internally inconsistent).

Unblock: a per-plex table (plex, TMT channel, subject ID, diagnosis, age, sex, PMI), e.g. meta_peptide.csv from the authors (corresponding author M. L. MacDonald), and the raw file-to-plex map (MM000505.raw ...).
