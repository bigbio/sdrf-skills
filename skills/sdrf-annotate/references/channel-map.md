# Reference: finding the channel-to-sample map (Step 6.1 of sdrf-annotate)

Read when the study is multiplexed (TMT, TMTpro, iTRAQ, plexDIA, dimethyl) and the
channel-to-sample map is not in the paper. Work the ladder in order; `build` refuses an
incomplete map and never fills a channel in.

### 6.0 Start here: let the tool find and check the map

Run `sdrf-tools channel-evidence <PXD> --out evidence --model <model id>` against an OpenAI-compatible gateway (https
URL in `SDRF_LLM_BASE_URL`, key in `LITELLM_API_KEY`). Without `--model` it only gathers; read `evidence/channel_bundle.txt`, write your answer as the JSON that file asks for,
and check it with `sdrf-tools channel-evidence <PXD> --out evidence --answer answer.json`.

What it does for you: it fetches the paper, the paper's supplementary tables (text, Excel, Word) and the deposit's small design files
(MaxQuant parameter files, sample sheets), cuts them to the passages that name channels, labels each passage with its
source id, and keeps only the answer entries whose `quote` is copied word for word from the source the entry names
and itself names both the channel and the sample (or condition) the entry assigns. Read `evidence/channel_map.json`:

- `map` holds the quote-checked candidates. Read each quote before you use the entry: it must establish this channel,
  this sample and, with several sets, this set. Cite the quote in the PR.
- `dropped` holds entries whose quote is not in their source. Never repair them; they are the model's guesses.
- `unknown` is what the sources do not say. A channel that is only in `unknown` has no map yet: go to 6.1, rung 2
  onward, and do not write it.
- `sets` more than 1 means several labelled sets. The same channel is then a different sample in each set; do not reuse
  one ten-channel layout for every file.

Rules that keep a small model honest, because the failures below are the ones that were actually produced:
1. The order of the file names is not a map. `Sample_1 ... Sample_10` in file order is a guess.
2. A condition that fits the study (control, treated) is not a map either; the channel for it must be stated.
3. If the verified map covers fewer channels than the reagent has (a 10-plex with 5 entries), the dataset is not
   annotated for the missing channels. If the source declares the others unused, give each unused channel its own
   input row with an empty `source name` and that run's file (`build` counts it and writes no SDRF row); otherwise
   BLOCK and say which channels are missing.
4. A fraction count that disagrees with the number of raw files (11 files for "10 fractions") is a question for the
   submitter, not a fraction number to assign.

### 6.1 Multiplexed: exhaust every source of the channel→sample map before BLOCKING
For TMT / TMTpro / plexDIA / dimethyl, each of the N rows per file needs a sample
identity, and inventing one is the worst failure this skill can produce. But a
missing map inside PRIDE is **not** proof that no map exists — for several
SCoPE2-lineage studies the layout files are deposited *outside* PRIDE entirely.
Work the ladder in order, and record in the report which rungs you checked:

1. **The paper + its supplementary** — a per-channel table, often Table S1.
2. **Deposited PRIDE files** (`files/all`) — a sample sheet, or per-channel sample
   names in the result tables. Beware the defaults that look like a map and are
   not: Proteome Discoverer writes every channel as `"Sample, n/a"` (and
   `StudyInformation.txt` as a bare `"Sample"` with empty groups), SpectroMine
   likewise. A generic label in all channels of all files means **no map**.
3. **Europe PMC supplementary** —
   `https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/supplementaryFiles`; if that gives no zip, BioStudies
   (see 1.3b in [gather-context.md](gather-context.md)).
4. **External repositories cited in the Data Availability / Code Availability
   statement** (Steps 1.3c and 1.4) — the rung most often skipped:

| Repository | Where to look |
|---|---|
| Zenodo | `https://zenodo.org/api/records/<record_id>` → `files[].links.self` |
| figshare | `https://api.figshare.com/v2/articles/<article_id>` |
| OSF | `https://api.osf.io/v2/nodes/<node_id>/files/` |
| Dryad | `https://datadryad.org/api/v2/datasets/doi%3A<encoded DOI>` |
| GitHub | the analysis repo — `annotation.csv`, layout/design files, the SCeptre/SCoPE2 config |
| GitLab (also self-hosted) | `https://<host>/api/v4/projects/<group%2Fproject>/repository/tree?recursive=true&per_page=100` |
| Mendeley Data, Bitbucket, Codeberg, institute repositories | the file list on the page or its API |

   Look for layout and sort files by name: `label_layout`, `sort_layout`,
   `sample_layout`, `file_sample_mapping`, `annotation.csv`, FACS exports, or a
   collated result object (`.h5ad`, `.rds`).

5. **Cross-validate what you reconstruct.** Rebuild the (file × channel) → sample
   map deterministically from the layout files, then check it against an
   independent artifact — the collated `.h5ad`/result matrix's cell identifiers,
   or the FACS export's per-cell records. Report the discrepancy count; a
   reconstruction you cannot cross-check is a hypothesis, not a map.

Layouts can **flip between runs** — never assume one layout covers every file.
Only after all five rungs are exhausted is the dataset BLOCKED; say in the report
which sources you checked and what each returned, so the block is auditable
rather than a shrug.

> **Worked example (PXD053053, TMTpro-16).** PRIDE had no usable map — the
> deposited PD `StudyInformation.txt` marked all 16 channels of all 96 files with
> the generic default, and the supplementary `mmc1.xlsx` was a generic-labelled
> abundance matrix. The real map was in the paper's **Zenodo deposit (record
> 12615623)**, cited in Data Availability: SCeptre `label_layout` / `sort_layout` /
> `sample_layout` / `file_sample_mapping`, plus `compiled_FACS_data.txt` (all 1152
> sorted cells with hypoxia time point and FUCCI phase) and
> `scMS_filtered_data.h5ad`. Reconstructed from the layout files and cross-checked
> against the h5ad QC cells: **0 discrepancies**, 1344 annotatable rows instead of
> a false BLOCK. PXD040455's map was likewise in a published Table S1, not in PRIDE.
