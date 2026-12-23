# Template completeness (`sdrf-tools completeness`)

How far an SDRF is from complete **for its templates**: which template columns are missing, how
many of their cells still need a value, and one 0..1 number that is reproducible and simple enough
to quote in a paper. Deterministic and offline; the column set comes from the same merged template
view `sdrf-tools contract` prints (sdrf-pipelines' registry, `extends` inheritance included;
a template's `excludes` applied as the validator applies them, so `metaproteomics` + `ms-proteomics`
does not require sample-metadata's organism columns).

```bash
sdrf-tools completeness file.sdrf.tsv                    # human-readable
sdrf-tools completeness a.sdrf.tsv b.sdrf.tsv --json     # one JSON document, one report per file
sdrf-tools completeness file.sdrf.tsv -t ms-proteomics -t human   # override the declared templates
sdrf-tools schema-check report.json                     # validate a saved --json report
```

`sdrf-tools score` is a different, heuristic quality score (specificity, consistency, design...);
its completeness dimension now reads requirement levels from the same template source.

## Which templates are scored (`templates_source`)

| source | when | notes |
|---|---|---|
| `given` | `--template name[@version]` | overrides the file; a pin scores against that release |
| `declared` | the file has `comment[sdrf template]` | `NT=human;VV=v1.1.0` and `human v1.1.0` both accepted; packed `NT=..;VV=..;NT=..` cells too. A declaration with no technology template (e.g. only `human`, which is not usable alone) gets the inferred one added (status `inferred`, issue `added_technology_template`) |
| `inferred` | no usable declaration | the parser's content detection (technology type, organism, marker columns), restricted to released templates, plus `ms-proteomics` when no technology template was found; reported as an `inferred_templates` issue |

Declared templates are always scored against the **current release** of each template. Each
declaration gets a status: `current`, `outdated_declaration` (an older major version, e.g.
`ms-proteomics v1.1.0`, `base v1.1.0`, `sample-metadata v1.0.0` against the 2.x core),
`older_version`, `unknown_version` (never released) or `no_version`. Unknown template names are
reported and not scored. In a union, each column takes the **strictest** requirement any template
gives it, so the order templates are listed in never changes the score.

## Cells

Per data row and template column (repeated columns pooled: a row is filled when any occurrence is):

| cell | counted as |
|---|---|
| a real value | filled |
| `not applicable`, column permits it | filled by exemption (`not_applicable_cells`, `not_applicable_share`) |
| `not available` | unfilled: legal where permitted, but carries no information |
| empty | unfilled |
| a placeholder that is not a reserved word (`N/A`, `unknown`, ...) | unfilled (`invalid_cells`) + `wrong_reserved_word` issue |
| a reserved word the column does not permit | unfilled (`invalid_cells`) + `reserved_word_not_allowed` issue |

Which words are reserved, and which placeholders are wrong, is the policy in
[format-rules.md](format-rules.md#reserved-words); the score only applies it. Reserved words are
matched case-insensitively: where the column permits the word, `Not Available` counts like
`not available` and is reported as `reserved_word_case`; where it does not, it is reported as
`reserved_word_not_allowed` only.

The score classifies only the two placeholders (`not available`, `not applicable`) and the wrong
placeholders. `pooled`, `normal` and `anonymized` are ordinary values to it, like any other value:
they are legal values in some columns (`characteristics[biological replicate]`,
`characteristics[pooled sample]`, the `characteristics[sample type]` list, `characteristics[disease]`,
and age, sex and individual in the human template)
and wrong in others, and whether a value is legal in its column is the validator's check
(`parse_sdrf validate-sdrf`), not the completeness score's.

Issues and cell counters look at different things in a repeated column. Issues are raised per
occurrence, while the counters classify the row by its best occurrence. A row with `N/A` in one
occurrence and `not available` in another is reported as `wrong_reserved_word` and counted in
`not_available_cells`, not `invalid_cells`.

## Formula — `metric_version: completeness/1`

    fill(c)  = filled rows of column c / data rows          (0 for an absent column)
    F_req    = mean fill(c) over required columns            -> required_cell_fill
    F_rec    = mean fill(c) over recommended columns (1 if none) -> recommended_column_fill
    F_opt    = mean fill(c) over optional columns            -> optional_column_fill (reported, not scored)

    completeness = (2 * F_req + F_rec) / 3
    if any required column is absent: completeness = min(completeness, 0.5)
    no data rows: completeness = 0

Required columns weigh twice as much as recommended ones; optional columns are left out because the
optional set is long and depends on the experiment. The cap keeps a file that cannot pass
validation (a required column is missing) below any file that has every required column filled.
Within a level every column weighs the same, so each mean is also the pooled cell fill of that level.

`distance` is the concrete to-do list: `missing_required_columns`, `missing_recommended_columns`,
`required_cells_to_fill`, `recommended_cells_to_fill` and their sum `cells_to_fill` (absent columns
count every row). `required_columns_present` gives x/y. Any change to the formula or the cell rules
gets a new `metric_version`.

The same score, and the same formula restricted to the acquisition and phenotype columns, are part of
the QC metrics that `sdrf-tools qc` computes for each provenance entry ([qc.md](qc.md)).

The JSON layout is fixed by `tools/schemas/template-completeness.schema.json`.
`reports` holds one entry per file that could be scored. A file that cannot be read (missing,
unreadable, not UTF-8) is named on stderr and makes the exit code 2; the others are still scored,
and the JSON on stdout stays valid (an empty `reports` list when no file could be scored). The
saved JSON does not list the failed files, so keep the exit code and the input list with it and
compare `reports[].file` against the inputs before treating a batch as complete.
