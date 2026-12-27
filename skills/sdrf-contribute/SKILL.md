---
name: sdrf-contribute
description: Use when the user has a completed SDRF annotation for a ProteomeXchange dataset and wants to contribute it back to the community via a PR to sdrf-annotated-datasets.
user-invocable: true
argument-hint: "[PXD accession and SDRF file path]"
---

# SDRF Contribution Workflow

> **Bundle paths.** `spec/`, `tools/` and `data/` ship with this skill, not with your working
> directory. Resolve every such path below against the bundle root (`SDRF_SKILLS_ROOT`, else
> `CLAUDE_PLUGIN_ROOT`, else your sdrf-skills checkout): `${SDRF_SKILLS_ROOT:-${CLAUDE_PLUGIN_ROOT}}/spec/sdrf-proteomics/TERMS.tsv`.
> The helpers are the `sdrf-tools` command (install notes: `sdrf-annotate/references/setup.md`; check with `sdrf-tools doctor`); no `PYTHONPATH` or bundle-root variable is needed to run them.
> Files the user is annotating stay relative to the working directory.

You are helping the user contribute an annotated SDRF file back to the community repository
(`bigbio/sdrf-annotated-datasets`). This is the final step after annotation, validation,
and review — closing the loop from "I annotated a dataset" to "the community can reuse it."

## Step 1: Check Prerequisites

### 1.1 Verify the PXD accession
- A ProteomeXchange accession (PXD######) must be provided
- If not provided, ask the user for it

### 1.2 Verify the SDRF content
- The SDRF must be available as a file on disk or from a previous annotation step
- If the user just finished `/sdrf-skills:sdrf-annotate`, the content is in the conversation
- Ask the user to confirm the file path or provide the content

### 1.3 Check if this is a new annotation or an update
Check if the PXD already exists in the community repository
(`bigbio/sdrf-annotated-datasets`):
```text
Look for: datasets/{PXD}/{PXD}.sdrf.tsv
```

You can check via the GitHub API without cloning:
```bash
gh api repos/bigbio/sdrf-annotated-datasets/contents/datasets/{PXD} \
  --silent && echo "exists" || echo "new"
```

Classify at the level of the **file you are about to write**, not the directory.
A PXD folder may legitimately hold several SDRFs with descriptive suffixes
(`PXD006430-tmt.sdrf.tsv` + `PXD006430-silac.sdrf.tsv`), so an existing folder
does not mean you are replacing anything:

```bash
gh api repos/bigbio/sdrf-annotated-datasets/contents/datasets/{PXD} \
  --jq '.[] | select(.name | endswith(".sdrf.tsv")) | .name' 2>/dev/null
```

- **New annotation**: your target filename is not in that listing → new
  contribution, even if the folder already exists. Name any sibling files in the
  PR so a reviewer can see how the sub-experiments divide.
- **Update**: your target filename IS in the listing → this **replaces a file
  someone else curated**, so it needs justification, not just a report.

For the update case, do not open the PR yet. Audit the file you are about to
replace, so the PR can say what was actually wrong with it. Abort on a failed
fetch rather than auditing a truncated or error-page file:

```bash
set -euo pipefail
url=$(gh api "repos/bigbio/sdrf-annotated-datasets/contents/datasets/{PXD}/{FILE}" --jq .download_url)
[ -n "$url" ] || { echo "could not resolve download URL — abort"; exit 1; }
curl -fsSL "$url" -o existing.sdrf.tsv
[ -s existing.sdrf.tsv ] || { echo "empty download — abort"; exit 1; }

sdrf-tools audit-existing existing.sdrf.tsv --accession {PXD} \
  --runs deposited_runs.txt --organism "<each organism PRIDE registers>"
```

Then:

- **The audit is clean and your version is merely different** → say so and ask the
  user whether to proceed. Replacing a correct annotation with an equivalent one
  costs reviewer time and can regress hand curation. Style-only changes are rarely
  worth a PR on their own.
- **The audit found defects** → proceed, and make the PR body lead with them:
  each defect, the evidence from the deposit, and what the new file does instead.
  A reviewer must be able to check the claim rather than trust it.

If `/sdrf-skills:sdrf-annotate` already ran its Step 0.5 gate for this accession, reuse that
audit instead of repeating it, and confirm the user chose `fix` or `reannotate`.
**Never open a PR that silently overwrites an existing annotation.**

## Step 2: Validate Before Contributing

Before contributing, the SDRF must pass validation:

1. **Validate the final file with its declared templates together**, where it was annotated (`{source_path}`, before Step 3 copies it). Pass one `-t` per template in a single call so that overrides apply. This example assumes the file declares `ms-proteomics` and `human`.
   ```bash
   parse_sdrf validate-sdrf -s {source_path}/{FILE} -t ms-proteomics -t human
   ```
   Then run the corpus's curation rules, stricter than the specification (organism part never `not available` or a placeholder; no contradicted label-free claim). Exit status 1 means a blocker to fix first:
   ```bash
   sdrf-tools rules {source_path}/{FILE} --record {source_path}/evidence/pride.json --files {source_path}/evidence/files.json
   ```
   Run the target repository's **SDRF review gate** separately before pushing. It also checks coordinate collisions and ragged rows. If a heuristic disagrees with the documented design, record both results and the supporting evidence. Resolve the discrepancy before claiming a clean review.

   **Zero-deletion & 2-dot upstream diff guard (mandatory before push and PR):**
   1. Stage only your target dataset folder (`git add datasets/{PXD}/`, never `git add -A`), then run `git diff --cached --name-status` and confirm every line is `A` for a new file (or `M` only on the audited file and its two sibling files in an explicit update) — abort if any `D`/`R` or unrelated dataset path appears.
   2. Upstream CI (`Validate SDRF`) evaluates a **2-dot diff** (`git diff base head`) against `bigbio/sdrf-annotated-datasets:main`. Branching from a stale fork `main` drags every upstream change since your fork diverged into your PR's validation run and breaks CI on unrelated datasets. Always branch from (or rebase onto) freshly fetched `upstream/main` and assert before pushing:
      ```bash
      git fetch upstream main
      git diff --name-status upstream/main HEAD
      ```
      Every output line must be strictly under `datasets/{PXD}/` (or `sandbox/{PXD}/`), with zero deletions (`D`).

2. **Run `/sdrf-skills:sdrf-annotate <file.sdrf.tsv>` (review mode)** for a thorough check including ontology verification. Skip it when the gate in step 3 and `sdrf-tools provenance check <file.sdrf.tsv> --require-review` already pass for this exact file: the review that produced it stands, and a second one would only add entries. For a person's `manual-edit` correction, skip the Step 9.5 review dispatch (see step 3).

3. **Require independent adversarial approval**:
   ```bash
   sdrf-tools review-gate gate --cwd <annotation repo root>   # the repository the SDRF was annotated in
   ```
   If the artifact is pending, dispatch a fresh reviewer using
   `skills/sdrf-adversarial-review/SKILL.md`, as `sdrf-annotate` Step 9.5 (items 4-6) describes:
   each report, and each repair, goes into the provenance record. If the SDRF changed since the
   record's last entry, record that change first (Step 9.5 item 5: a `revise` entry with
   `--diff-from` the version the last entry describes, with reasons); `append --step review` refuses otherwise. The contributing/producer context
   must not create its own approval receipt. Any edit by an agent after approval
   requires a new review. A person's correction is the exception: recorded as one
   `manual-edit` entry with `--actor-kind human`, it needs no review entry, because
   the maintainer who approves the PR reviews it (see "For updates" below). For such a
   correction the gate above reports the SDRF as `PENDING` (no receipt); that is expected:
   do not dispatch a reviewer, and rely on the provenance check in step 4 (with the base).

4. **Check the provenance record.** The SDRF ships with two siblings: `<stem>.evidence.json` and
   `<stem>.provenance.json` (for `{PXD}-tmt.sdrf.tsv`, the stem is `{PXD}-tmt`). Without both, stop:
   go back to `/sdrf-skills:sdrf-annotate` (Step 9.5 writes them). For a person's correction of a
   dataset without sidecars, follow "Correcting a published dataset" in
   `sdrf-annotate/references/provenance.md` instead: its `append` writes both. Mode A step 6 runs
   `sdrf-tools provenance check --require-review`, with the published SDRF and record as the base
   for an update. If it fails, do not open the PR.

5. **Check file structure** (checks only; any byte you change breaks the approval receipt and the
   provenance record, so if one fails, go back to `sdrf-annotate`: fix the tables, rebuild, Step 9.5
   items 5-6, then contribute):
   - All rows have the same number of columns (no ragged rows)
   - No trailing whitespace in column names or values
   - File is valid TSV (tab-delimited)
   - File extension is `.sdrf.tsv`

Do NOT proceed to contribution if there are validation errors.
Warnings are acceptable — mention them but allow the user to proceed.

## Step 3: Prepare the File

### 3.1 File naming convention
The community repository (`bigbio/sdrf-annotated-datasets`) uses this structure:
```text
datasets/
└── {PXD}/
    ├── {PXD}.sdrf.tsv
    ├── {PXD}.evidence.json      # evidence manifest
    └── {PXD}.provenance.json    # provenance record
```

For datasets with multiple sub-experiments:
```text
datasets/
└── {PXD}/
    ├── {PXD}-celllines.sdrf.tsv
    └── {PXD}-tissues.sdrf.tsv
```

### 3.2 Save the file
Copy the SDRF byte for byte (`cp`, as Mode A step 5 does; never re-save content from the
conversation) to the correct path (note the top-level `datasets/`):
```text
datasets/{PXD}/{PXD}.sdrf.tsv
```
If the SDRF still has unverifiable sample->file/channel maps or demographics, put it under
`sandbox/{PXD}/` instead (CI-exempt) with the reasons under `blockers` in `{PXD}.evidence.json`
([Blocked datasets](../sdrf-annotate/references/gather-context.md#blocked-datasets)) — never PR unresolved data to `datasets/`.

Check that the file (a failure goes back to `sdrf-annotate`, as in Step 2 item 5):
- Uses tab delimiters (not spaces or commas)
- Has a single trailing newline at the end
- Has no BOM (byte order mark)
- Uses Unix line endings (LF, not CRLF)

## Step 4: Contribute

Ask the user which mode they prefer:

### Mode A — Automated (recommended if `gh` CLI is available)

Execute the full contribution flow using a blobless sparse checkout (about 10 MB) anchored directly to `upstream/main` (avoiding multi-hundred-MB full clones and stale-fork `main` divergence):

```bash
set -euo pipefail

FILE="{FILE}"                 # the target file chosen in Step 1.3, e.g. {PXD}.sdrf.tsv or {PXD}-tmt.sdrf.tsv
TARGET="datasets/{PXD}/$FILE"
BRANCH="annotation/{PXD}"
UPSTREAM=https://github.com/bigbio/sdrf-annotated-datasets.git

# 1. Ensure the user's fork exists (without a full clone)
gh repo fork bigbio/sdrf-annotated-datasets --clone=false
FORK_USER="$(gh api user --jq .login)"
FORK="https://github.com/${FORK_USER}/sdrf-annotated-datasets.git"

# open PR on this branch from the user's fork (gh pr list --head takes a bare branch name, so filter the owner)
existing_pr() {
  gh pr list --repo bigbio/sdrf-annotated-datasets --head "$BRANCH" --state open \
    --json url,headRepositoryOwner \
    --jq ".[] | select(.headRepositoryOwner.login == \"$FORK_USER\") | .url" | head -n 1
}

# 2. Retry safety: a previous run may have pushed, or even opened the PR, before failing
EXISTING_PR="$(existing_pr)"
if [ -n "$EXISTING_PR" ]; then
  echo "Open PR already exists: $EXISTING_PR"; exit 0
fi
if git ls-remote --exit-code --heads "$FORK" "$BRANCH" >/dev/null; then
  echo "$BRANCH is already on your fork with no open PR: open the PR from it (step 8), or delete the branch before starting again" >&2
  exit 1
fi

# 3. Create a small blobless sparse checkout tracking upstream/main directly
WORKDIR="$(mktemp -d /tmp/sdrf-annotated-datasets.XXXXXX)"
git clone --filter=blob:none --no-checkout --depth 1 "$UPSTREAM" "$WORKDIR"
cd "$WORKDIR"
git remote rename origin upstream
git remote add origin "$FORK"
git sparse-checkout init --no-cone
git sparse-checkout set "/datasets/{PXD}/"
git checkout -b "$BRANCH" upstream/main

# 4. Guard against concurrent upstream merges since Step 1.3
#    (for a new file contribution, abort if the target file landed upstream meanwhile)
if git ls-tree --name-only upstream/main "$TARGET" | grep -q .; then
  echo "$TARGET already exists on upstream/main — switch to the update audit flow" >&2
  exit 1
fi

# 5. Copy the validated file and its evidence manifest and provenance record; commit only those paths
STEM="${FILE%.sdrf.tsv}"
DIR="datasets/{PXD}"
mkdir -p "$DIR"
for f in "$FILE" "$STEM.evidence.json" "$STEM.provenance.json"; do
  cp "{source_path}/$f" "$DIR/$f"
done

# 6. Provenance check: refuse the PR if it fails. For an update, the published SDRF and record are the base.
CHECK=(sdrf-tools provenance check "$TARGET" --require-review)
if git cat-file -e "upstream/main:$TARGET" 2>/dev/null; then
  BASE_DIR="$(mktemp -d)"
  git show "upstream/main:$TARGET" > "$BASE_DIR/base.sdrf.tsv"
  CHECK+=(--base-sdrf "$BASE_DIR/base.sdrf.tsv")
  if git cat-file -e "upstream/main:$DIR/$STEM.provenance.json" 2>/dev/null; then
    git show "upstream/main:$DIR/$STEM.provenance.json" > "$BASE_DIR/base.provenance.json"
    CHECK+=(--base-record "$BASE_DIR/base.provenance.json")
  fi
fi
"${CHECK[@]}" || { echo "provenance check failed: fix the record in the annotation, then start again" >&2; exit 1; }

git add "$TARGET" "$DIR/$STEM.evidence.json" "$DIR/$STEM.provenance.json"
git commit -m "Add SDRF annotation for {PXD}"

# 6b. Re-fetch upstream, re-check the target, then enforce the 2-dot diff & zero-deletion guard
BASE="$(git rev-parse upstream/main)"
git fetch --depth 1 upstream main
if [ "$(git rev-parse upstream/main)" != "$BASE" ]; then
  if git ls-tree --name-only upstream/main "$TARGET" | grep -q .; then
    echo "$TARGET landed on upstream/main after the clone — switch to the update audit flow" >&2
    exit 1
  fi
  git rebase --onto upstream/main HEAD~1
fi
DIFF_OUT="$(git diff --name-status upstream/main HEAD)"
echo "$DIFF_OUT"
echo "$DIFF_OUT" | awk -v d="$DIR/" -v s="$STEM" \
  '$1 != "A" || ($2 != d s ".sdrf.tsv" && $2 != d s ".evidence.json" && $2 != d s ".provenance.json") { exit 1 }'

# 7. Push to the user's fork
git push -u origin "$BRANCH"

# 8. Idempotent PR creation (GitHub GraphQL 504s can create a PR server-side while returning an error;
#    always check for an existing open PR on this head branch before calling gh pr create)
EXISTING_PR="$(existing_pr)"

if [ -n "$EXISTING_PR" ]; then
  echo "Open PR already exists: $EXISTING_PR"
else
  gh pr create \
    --repo bigbio/sdrf-annotated-datasets \
    --base main \
    --head "${FORK_USER}:${BRANCH}" \
    --title "Add SDRF annotation for {PXD}" \
    --body "$(cat <<'EOF'
## Add SDRF annotation for {PXD}

**Dataset**: [{PXD}](https://www.ebi.ac.uk/pride/archive/projects/{PXD})
**Organism**: {organism}
**Templates**: {template_list}
**Rows**: {row_count} | **Columns**: {col_count}
**Factor values**: {factor_description}

### Evidence
{Key sample and run mappings, sources for disputed settings, and any limitations or CI dependencies, summarised from `<stem>.evidence.json`. Local sources it cites (`evidence/...`) and the review reports the provenance record refers to are not part of this PR.}

**Source conflicts**: {the `conflicts: N (M unresolved: 'column', ...); uncertainties: K` line `sdrf-tools schema-check <stem>.evidence.json` prints; name each unresolved conflict and each uncertainty with its column, so the maintainer sees what a person still has to settle}

### Validation
- [ ] Validated with `parse_sdrf validate-sdrf` (all declared templates together)
- [ ] Passed the repository SDRF review gate
- [ ] `sdrf-tools rules` reports no blocker (organism part, label)
- [ ] Ontology terms verified via OLS
- [ ] Coordinate rows unique; no ragged rows
- [ ] Clean 2-dot diff against `upstream/main` (`datasets/{PXD}/` only, zero deletions)
- [ ] Evidence manifest and provenance record included; `sdrf-tools provenance check --require-review` passed

_Tick each box only after it actually passes._
EOF
)"
fi
```

> **Reusing an existing local clone across multiple contributions:** create sparse worktrees per accession (`git fetch upstream main && git worktree add --no-checkout <dir> -b "$BRANCH" upstream/main && git -C <dir> sparse-checkout set --no-cone "/datasets/{PXD}/" && git -C <dir> reset --hard HEAD` — the last command populates the sparse worktree, which `--no-checkout` leaves empty). Use `-b`, not `-B`: if `$BRANCH` already exists, `-b` stops instead of resetting it and losing unpushed commits; reuse that branch (`git worktree add <dir> "$BRANCH"`) or rename it first. Remove the worktree and run `git worktree prune` once the PR is submitted, and if a branch falls behind `upstream/main`, rebase it onto freshly fetched `upstream/main` and re-run steps 6 and 6b before pushing.

Before executing, present the full plan to the user and ask for confirmation.
Fill in the template variables from the SDRF content:
- `{organism}`: from `characteristics[organism]` unique values
- `{template_list}`: from `comment[sdrf template]` columns
- `{row_count}`: number of data rows (excluding header)
- `{col_count}`: number of columns
- `{factor_description}`: from `factor value[...]` column names and unique values

### Mode B — Guided (show commands for the user to run)

Present the same sequence of commands as Mode A, but as a copyable code block
with all variables already filled in. The user copies and executes them.

Preface with:
```text
Here are the commands to contribute your SDRF annotation to the community repository.
Copy and run them in your terminal:
```

### For updates to existing annotations

If the target `.sdrf.tsv` file already exists on `upstream/main`, adjust:
- Skip the new-file `git ls-tree` aborts in steps 4 and 6b (having completed the Step 1.3 defect audit)
- Step 6b 2-dot diff guard: allow `M` on the SDRF and its two siblings only — replace `$1 != "A"` with `$1 !~ /^[AM]$/` in the `awk` line (still zero deletions and zero unrelated paths)
- Step 6 passes the published SDRF (and its provenance record, when it has one) as the base: the new record must continue from the published file and keep every published entry
- A person's correction (for example after feedback from the original authors) needs no new review entry: edit the SDRF, append one `manual-edit` entry with `--actor-kind human --diff-from <published SDRF>` (`sdrf-annotate/references/provenance.md`, "Correcting a published dataset"), and say in the PR description where the information comes from. `append` updates the evidence manifest's `artifact_sha256`; no new evidence source is required (for a dataset with no sidecars yet, `append` writes a minimal manifest itself from `--note`). Use `--actor-kind human` only when the person edited the file themselves; if you made the edit, even at their request or with information they supplied, record it with `--actor-kind agent` and get the review in step 3. Changes by an agent always need that review
- PR title: `Update SDRF annotation for {PXD}`
- Commit message: `Update SDRF annotation for {PXD}`
- PR body: lead with a "Changes & Defect Audit" section explaining each defect in the existing file, the primary evidence, and what changed
- Branch name: `annotation/{PXD}-update`

## Step 5: Post-Contribution

After the PR is created:

1. **Show the PR URL** so the user can track it
2. **Explain the review process**:
   - Community reviewers will check the annotation for correctness
   - Automated CI will run `sdrf-pipelines validate-sdrf` on the PR
   - Reviewers may request changes (more specific ontology terms, missing columns, etc.)
   - Once approved, the annotation is merged and available to the community
3. **Thank the user** for contributing to the community annotation effort
4. **Mention impact**: The annotation will be available in PRIDE's SDRF Explorer and
   usable by analysis pipelines (quantms, sdrf-pipelines) for automated reprocessing

## Important Rules

- NEVER create a PR without user confirmation
- NEVER branch from a stale fork `main` or push without verifying `git diff --name-status upstream/main HEAD` touches only `datasets/{PXD}/` (or `sandbox/{PXD}/`) with zero deletions
- NEVER call `gh pr create` without first checking for an open PR on `$BRANCH` from the user's fork (`gh pr list --head "$BRANCH" --state open --json url,headRepositoryOwner`, filtered on the owner; `--head` does not accept `owner:branch`) to prevent duplicate PRs after transient HTTP 504 timeouts
- When contributing multiple datasets in a batch, pass `--limit 500` when listing open PRs (avoiding `gh pr list`'s default 30-item truncation) and pause opening new PRs whenever an open human maintainer review comment is unresolved so systemic feedback is addressed first
- NEVER skip validation before contributing
- NEVER open a PR without `<stem>.evidence.json` and `<stem>.provenance.json`, or when `sdrf-tools provenance check` fails
- NEVER modify the SDRF content during the contribution step (that's what ``sdrf-tools fix` (patterns: `sdrf-annotate/references/fix-patterns.md`)` and `/sdrf-skills:sdrf-annotate <file.sdrf.tsv> (review mode)` are for)
- If the user doesn't have `gh` CLI installed, always fall back to Mode B (guided commands)
- If the user doesn't have a GitHub account, explain that one is needed and point to https://github.com/signup
- For non-PXD accessions (MSV, PMID), the same workflow applies — just use the accession as the folder name
