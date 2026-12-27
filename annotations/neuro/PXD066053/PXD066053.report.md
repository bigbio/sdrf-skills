# PXD066053: BLOCKED (broken raw deposit: Bruker .d folders flattened, one run's data at most)

Study: Guldner et al. 2026, Nature 650:930, doi:10.1038/s41586-025-09987-9 (BONCAT neuronal aggregome, aged mouse brain).

No SDRF was built. The FTP directory (https://ftp.pride.ebi.ac.uk/pride/data/archive/2025/11/PXD066053/, listed 2026-12-27) holds the contents of Bruker
.d folders as loose files. It has one `analysis.tdf` and one `analysis.tdf_bin` (2.5 GB) but about 22 time-stamped execution logs, which suggests
that same-named files from several runs overwrote each other. `SampleInfo.xml` names one run, `2829_10p_Slot2-10_1_2849.d` (sample `2829_10p`), which
is not a deposited file or folder. The only other data file is `250603_Stanford_AgedAgg.sne` (778 MB, not opened).
The paper describes 11 BONCAT and 11 background mice for this aggregate experiment.

To unblock: redeposit each run as its own .d archive (.d.zip), with a run-to-animal / BONCAT-versus-background table.
