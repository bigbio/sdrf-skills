# sdrf-skills for Codex

## Installation

First, ensure submodules are initialized and install dependencies:

```bash
git submodule update --init --recursive
conda env create -f environment.yml && conda activate sdrf-skills
# Or: pip install -r requirements.txt
# The skills resolve spec/, tools/ and data/ against SDRF_SKILLS_ROOT. Run from the checkout;
# this writes its absolute path to your shell profile (in an image, use ENV):
echo "export SDRF_SKILLS_ROOT=\"$PWD\"" >> ~/.bashrc
```

Symlink the skills and spec directories into your Codex agents skills path:

```bash
ln -s "$(pwd)/skills" ~/.agents/skills/sdrf-skills
ln -s "$(pwd)/spec" ~/.agents/skills/sdrf-skills/spec
ln -s "$(pwd)/tools" ~/.agents/skills/sdrf-skills/tools   # contract and build helpers
```

Or copy both directories:

```bash
cp -r skills/ ~/.agents/skills/sdrf-skills/
cp -r spec/ ~/.agents/skills/sdrf-skills/spec/
cp -r tools/ ~/.agents/skills/sdrf-skills/tools/
```

## What it provides

Five skills (SKILL.md files) that encode expert-level SDRF annotation methodology; `sdrf-annotate` carries
seventeen `references/` it reads on demand:

| Skill | Purpose |
|-------|---------|
| sdrf-annotate | Full annotation: PXD → PRIDE + paper → draft SDRF |
| sdrf-adversarial-review | Independent fresh-context falsification review with hash-bound approval |
| sdrf-contribute | Contribute annotation via PR to community repo |
| sdrf-campaign | Screen a class of studies against your criteria, then annotate the included ones |

## Bundled tools: contract and build

Install the helpers once: `pip install -e <sdrf-skills checkout>` (brings `sdrf-pipelines`), then `sdrf-tools doctor`.

Two deterministic helpers keep annotation short and structurally valid. Run them as `sdrf-tools ...`:

- `sdrf-tools contract -t ms-proteomics [-t human ...]` — prints the column contract of the
  template union: every column in order, required/optional/multiple, value form, permitted reserved
  words and the ontologies to search. Read this instead of `TERMS.tsv` and the template YAMLs.
- `sdrf-tools build --samples samples.tsv --technical technical.tsv --files files.json
  -t ms-proteomics [-t ...] -o output.sdrf.tsv` — expands a sample table (one row per source and
  replicate; `files` = the fractions of one injection; `label` = `label free sample` or one channel)
  plus a technical table (run-level `comment[...]` values, `|` between multiple values) into the SDRF:
  fractions, technical replicates, channel rows, repeated columns and column order are decided by
  code. It refuses, and writes nothing, on a file outside `files.json`, a file claimed twice, two rows
  sharing a (source, biological replicate, technical replicate, fraction, label) coordinate, or an incomplete
  channel map — it never fills a channel in.

Fix validation errors in the two tables and rebuild; never edit the SDRF by hand.

## Usage

Each SKILL.md file contains a complete workflow. Reference them from your Codex instructions:

```text
When annotating SDRF files, follow the workflow in skills/sdrf-annotate/SKILL.md
```

For autonomous loops, reference:

```text
Use the workflow in skills/sdrf-campaign/SKILL.md with target, criteria, profile, focus_fields, budget, stop and write settings.
```

## Prerequisites

These skills reference external APIs (OLS, PRIDE, PubMed) for ontology validation
and metadata retrieval. Configure appropriate API access in your Codex environment.

## The review gate on this platform

Every annotation must end with `sdrf-adversarial-review` run in a context that never saw the producer's
reasoning. Claude Code dispatches it automatically at annotate's Step 9.5. Here, tell the annotating session
that an external reviewer runs the review, so it writes the evidence manifest, the Step 9
validation output and the `annotate` entry of the provenance record, and stops (Step 9.5). Then open
a **separate session**, give it only the original request, the SDRF path, the evidence manifest, the
spec revision, the validation output and a path outside the worktree for its report JSON, and have
it follow `skills/sdrf-adversarial-review/SKILL.md` and run `approve` on a PASS. Recording the review
is your job: for PASS or FAIL, before anything changes, append the report with
`sdrf-tools provenance append <PXD>.sdrf.tsv --step review --actor-kind agent --actor-name sdrf-adversarial-review --role reviewer --model <id|unknown> --review-report <report.json>`
(rules: `skills/sdrf-annotate/references/provenance.md`). On a FAIL, run the annotating session
again with the findings: it records its repair as an entry that addresses that review and stops again.
Then enforce the receipt with
`sdrf-tools review-gate gate --cwd <repo-root>` (exit 1 = review still pending) and
`sdrf-tools provenance check <PXD>.sdrf.tsv --require-review`. Never let the session that
wrote the file approve it.
