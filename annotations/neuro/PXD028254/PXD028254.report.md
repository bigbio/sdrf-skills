# PXD028254: BLOCKED

Status: BLOCKED. No SDRF, manifest or provenance record was written.

## Reason
PRIDE holds 72 files for PXD028254: 12 peak lists (`1.mgf` to `12.mgf`, which PRIDE files under category RAW) and
60 Mascot Protein View pages (`*.mht`, category SEARCH). No vendor raw file (`.raw` from the Finnigan LCQ) is
deposited, and `comment[data file]` must not point to a peak list.

## Checked
- PRIDE project record, full file list (PRIDE API `/files/all` and the FTP folder).
- Publication (PMC9265747), Methods: in-gel digestion of tandem-affinity-purified LMO2 partners from U87MG cells,
  Finnigan LCQ; PXD028254 is cited there.
- One Mascot page (`1_1.mht`): its source is also an `.mgf` (`180711_(18-112)_GM2-1.mgf`).
- Not read, because they cannot lift the block: supplement, other `.mht` pages.

The dataset is neuro-related (glioblastoma).

## What would unblock it
The submitters deposit the LCQ `.raw` files for the 12 peak lists, with the gel band (and IgG or LMO2 lane) behind each.
