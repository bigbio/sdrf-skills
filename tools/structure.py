"""Structural invariants an SDRF must satisfy whatever the experiment is.

These are the rules a file can be checked against without knowing any biology: one acquisition
method per file, a template declaration that is constant and agrees with the data, multi-valued
annotations carried as repeated columns, factor columns last, reserved words lowercase and only
where TERMS.tsv permits them, sample properties written bare, a row coordinate that identifies
each measurement exactly once, and no SDRF 1.x / lesSDRF forms that 2.0.0 replaced. Each is decidable
from the file alone (reserved words against the bundled spec), so a model can be told to run this
before it finishes rather than be trusted to remember.

Motivated by bigbio/sdrf-skills#85, where a weak model produced files that mixed DDA and DIA rows,
varied the template declaration row by row, and packed two templates into one cell. Only the last
of those was caught by parse_sdrf; the other two validated cleanly.
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from tools.column_ontology_map import resolve_terms_tsv
from tools.sdrf_parser import SDRFFile, parse_sdrf, parse_template_value

ACQUISITION_COLUMN = "comment[proteomics data acquisition method]"
TEMPLATE_COLUMN = "comment[sdrf template]"

#: PRIDE accessions for data-independent acquisition and its descendants.
DIA_ACCESSIONS = {"PRIDE:0000450", "PRIDE:0000650", "PRIDE:0000447"}
#: PRIDE accession for data-dependent acquisition.
DDA_ACCESSIONS = {"PRIDE:0000627"}
#: Templates that constrain the acquisition method of every row.
DIA_TEMPLATES = {"dia-acquisition"}
#: Order matters: it lines up with TERMS.tsv's allow_not_available / allow_not_applicable.
RESERVED_WORDS = ("not available", "not applicable")
SOURCE_COLUMN = "source name"
REPLICATE_COLUMN = "comment[technical replicate]"
BIO_REPLICATE_COLUMN = "characteristics[biological replicate]"
FRACTION_COLUMN = "comment[fraction identifier]"
LABEL_COLUMN = "comment[label]"
DATA_FILE_COLUMN = "comment[data file]"
TECHNOLOGY_COLUMN = "technology type"
#: NT=/AC= key-value form. Belongs to comment[...]; sample properties are bare.
NT_AC_RE = re.compile(r"\b(NT|AC)=", re.I)
#: spiked compound has its own AC= key but no NT= key (the compound name is CN=).
SPIKED_COMPOUND_COLUMN = "characteristics[spiked compound]"
SPIKED_NT_KEY_RE = re.compile(r"(?:^|;)\s*NT\s*=", re.I)
#: Trailing technical-replicate / re-injection token mistakenly baked into `source name`.
TECH_REP_SOURCE_RE = re.compile(
    r"^(?P<stem>.+?)[_-](?:tech(?:[_-]?rep)?|inj(?:ection)?|tr)[_-]?(?P<idx>\d+)$",
    re.I,
)
#: The core templates went to 2.0.0 with the specification; every other template keeps its own
#: version (README.adoc, Migrating from 1.x to 2.0.0), so `human v1.1.0` is current.
CORE_TEMPLATES = {"base", "sample-metadata", "ms-proteomics"}
#: SDRF 1.x / lesSDRF columns that no 2.0.0 template defines -> where 2.0.0 records the same thing.
LEGACY_COLUMNS = {
    "comment[dia method]": "comment[proteomics data acquisition method] "
                           "(NT=diaPASEF;AC=PRIDE:0000650, NT=SWATH MS;AC=PRIDE:0000447)",
    "comment[tool metadata]": "comment[sdrf annotation tool] (e.g. lesSDRF v0.1.0)",
    "characteristics[mhc class]": "characteristics[mhc protein complex]",
    "characteristics[mhc allele]": "characteristics[mhc typing]",
    "characteristics[hla typing]": "characteristics[mhc typing]",
    "characteristics[hla typing method]": "characteristics[mhc typing method]",
    # Renamed and moved in 2.0.0 (README.adoc, "Renamed and moved columns" and "Migrating from 1.x")
    "comment[ms2 analyzer type]": "comment[ms2 mass analyzer]",
    "comment[depletion]": "characteristics[depletion]",
    "characteristics[strain/breed]": "characteristics[strain or breed]",
    "characteristics[ecotype/cultivar]": "characteristics[strain or breed]",
    "characteristics[cultured cell]": "the cell-lines template's characteristics[cell line] (Cellosaurus accession)",
}
#: Columns whose values are literal text (names, file names, numbers), never key=value data, so
#: key=value rules do not read or rewrite them.
LITERAL_COLUMNS = {
    "source name", "assay name",
    "comment[data file]", "comment[file uri]",
    "comment[associated data file]", "comment[associated file uri]",
    "comment[fraction identifier]", "comment[technical replicate]",
    "characteristics[biological replicate]",
}


def is_literal_column(raw_name: str) -> bool:
    """Whether a column holds literal text (see LITERAL_COLUMNS); a pandas `.1` suffix is ignored."""
    return re.sub(r"\]\.\d+$", "]", raw_name.strip().lower()) in LITERAL_COLUMNS
VERSION_MAJOR_RE = re.compile(r"^v?(\d+)\.")
#: A key whose whole value is a python list (TA=['C'], TA=[]), as lesSDRF wrote it. TS (target
#: site, README.adoc modification keys) and CS (cleavage site) hold regular expressions, where a
#: bracket class such as TS=[ST]P or CS=[K](?!P) is ordinary syntax, so they are never read as lists;
#: and the closing ']' must end the value, so a bracket class followed by more pattern is not one.
PY_LIST_KEY_RE = re.compile(
    r"(?:^|;)\s*(?P<key>(?![TtCc][Ss]\s*=)[A-Za-z]{2})\s*=\s*\[(?P<items>[^\]]*)\]\s*(?=;|$)"
)


@dataclass(frozen=True)
class Finding:
    """One violated invariant. `rule` is stable, so callers can filter or suppress by name."""

    rule: str
    message: str
    column: str | None = None

    def __str__(self) -> str:
        where = f" [{self.column}]" if self.column else ""
        return f"{self.rule}{where}: {self.message}"


def acquisition_family(value: str) -> str | None:
    """'dia', 'dda', or None when the value names neither.

    Reads the accession first, since it is unambiguous, and falls back to the label. Matching on
    'independent' before 'dependent' matters: the former contains the latter as a substring.
    """
    text = value.strip()
    if not text:
        return None
    upper = text.upper()
    if any(ac in upper for ac in DIA_ACCESSIONS):
        return "dia"
    if any(ac in upper for ac in DDA_ACCESSIONS):
        return "dda"
    lowered = text.lower()
    if "independent" in lowered:
        return "dia"
    if "dependent" in lowered:
        return "dda"
    return None


def _column_values(sdrf: SDRFFile, raw_name: str) -> list[tuple[str, list[str]]]:
    """(column key, per-row values) for every column carrying this header."""
    return [(key, [row.get(key, "") for row in sdrf.rows]) for key in sdrf.all_keys_for_name(raw_name)]


def check_single_acquisition_method(sdrf: SDRFFile) -> list[Finding]:
    """DDA and DIA runs belong in separate files: they are different experiments."""
    findings = []
    for _key, values in _column_values(sdrf, ACQUISITION_COLUMN):
        families = {f for f in (acquisition_family(v) for v in values) if f}
        if len(families) > 1:
            findings.append(
                Finding(
                    "mixed-acquisition-methods",
                    f"file mixes {' and '.join(sorted(families)).upper()} runs; "
                    "annotate each acquisition method in its own SDRF",
                    ACQUISITION_COLUMN,
                )
            )
    return findings


def check_template_declaration_constant(sdrf: SDRFFile) -> list[Finding]:
    """The template set describes the file, so it cannot differ between rows."""
    findings = []
    for key, values in _column_values(sdrf, TEMPLATE_COLUMN):
        distinct = {v.strip() for v in values if v.strip()}
        if len(distinct) > 1:
            findings.append(
                Finding(
                    "template-varies-by-row",
                    f"declares {len(distinct)} different template values "
                    f"({', '.join(sorted(distinct))}); the declaration describes the file, not the row",
                    key,
                )
            )
    return findings


def check_one_template_per_cell(sdrf: SDRFFile) -> list[Finding]:
    """Several templates are several repeated columns, never one ';'-joined cell."""
    findings = []
    for key, values in _column_values(sdrf, TEMPLATE_COLUMN):
        for value in {v.strip() for v in values if v.strip()}:
            if value.upper().count("NT=") > 1:
                findings.append(
                    Finding(
                        "multiple-templates-in-one-cell",
                        f"{value!r} packs several templates into one cell; repeat the "
                        f"{TEMPLATE_COLUMN} column once per template instead",
                        key,
                    )
                )
    return findings


def check_template_matches_acquisition(sdrf: SDRFFile) -> list[Finding]:
    """A declared dia-acquisition template and a DDA value contradict each other."""
    declared = {t.nt.strip().lower() for t in sdrf.detected_templates() if t.nt}
    # detected_templates() keeps only the last NT= of a packed cell, so read the raw values too.
    for _key, values in _column_values(sdrf, TEMPLATE_COLUMN):
        for value in values:
            for part in value.split(";"):
                if part.strip().upper().startswith("NT="):
                    declared.add(parse_template_value(part.strip()).nt.strip().lower())
    if not declared & DIA_TEMPLATES:
        return []
    findings = []
    for _key, values in _column_values(sdrf, ACQUISITION_COLUMN):
        offending = sorted({v.strip() for v in values if acquisition_family(v) == "dda"})
        if offending:
            findings.append(
                Finding(
                    "template-contradicts-acquisition",
                    f"declares a DIA template but annotates {', '.join(offending)}; "
                    "the declared template and the acquisition method must agree",
                    ACQUISITION_COLUMN,
                )
            )
    return findings


def check_factor_values_last(sdrf: SDRFFile) -> list[Finding]:
    """factor value[...] columns close the file, after everything they are a factor of."""
    names = sdrf.column_names()
    factor_positions = [i for i, n in enumerate(names) if n.lower().startswith("factor value[")]
    if not factor_positions:
        return []
    trailing = set(range(len(names) - len(factor_positions), len(names)))
    if set(factor_positions) == trailing:
        return []
    after = [names[i] for i in range(min(factor_positions) + 1, len(names)) if i not in factor_positions]
    return [
        Finding(
            "factor-values-not-last",
            f"{len(after)} column(s) follow a factor value column ({', '.join(after[:3])}"
            f"{'...' if len(after) > 3 else ''}); factor value columns come last",
        )
    ]


def reserved_word_rules(spec_path: str | Path | None = None) -> dict[str, tuple[bool, bool]]:
    """term -> (may say 'not available', may say 'not applicable'), from TERMS.tsv.

    Empty when the spec submodule is absent, which makes the check silent rather than wrong.
    TERMS.tsv is CRLF-terminated with a blank row, so read it with newline='' and strip every
    field: 'false\\r' is truthy compared naively.
    """
    path = resolve_terms_tsv(spec_path)
    if path is None:
        return {}
    rules: dict[str, tuple[bool, bool]] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            term = (row.get("term") or "").strip()
            if not term:
                continue
            rules[term.lower()] = (
                (row.get("allow_not_available") or "").strip().lower() == "true",
                (row.get("allow_not_applicable") or "").strip().lower() == "true",
            )
    return rules


def check_reserved_words_allowed(sdrf: SDRFFile, spec_path: str | Path | None = None) -> list[Finding]:
    """'not available' / 'not applicable' only where TERMS.tsv permits them.

    Where a column forbids both, the annotation is to omit the column, not to fill it with a
    reserved word: characteristics[cell line] on a tissue experiment is the common case.
    """
    rules = reserved_word_rules(spec_path)
    if not rules:
        return []
    findings = []
    for index, column in enumerate(sdrf.columns):
        allowed = rules.get((column.inner_name or column.raw_name).strip().lower())
        if allowed is None:
            continue
        permitted = {word for word, ok in zip(RESERVED_WORDS, allowed) if ok}
        used = {v.strip().lower() for v in sdrf.unique_values(sdrf.key_for_column(index))}
        for word in sorted(used & set(RESERVED_WORDS) - permitted):
            findings.append(
                Finding(
                    "reserved-word-not-allowed",
                    f"{word!r} is not an allowed value for this column; omit the column instead",
                    column.raw_name,
                )
            )
    return findings


def check_reserved_word_case(sdrf: SDRFFile) -> list[Finding]:
    """Reserved words MUST be lowercase: 'Not available' is wrong in every column.

    check_reserved_words_allowed compares case-insensitively, so it says whether the column takes
    the word at all; this says how the word is spelled, whatever the column permits.
    """
    findings = []
    for index, column in enumerate(sdrf.columns):
        for value in sorted({v.strip() for v in sdrf.unique_values(sdrf.key_for_column(index))}):
            if value.lower() in RESERVED_WORDS and value != value.lower():
                findings.append(
                    Finding(
                        "reserved-word-case",
                        f"{value!r} is a reserved word and must be lowercase: {value.lower()!r}",
                        column.raw_name,
                    )
                )
    return findings


def _row_value(sdrf: SDRFFile, row: dict, raw_name: str, default: str = "") -> str:
    keys = sdrf.all_keys_for_name(raw_name)
    return row.get(keys[0], default).strip() if keys else default


def check_technical_replicate_indices(sdrf: SDRFFile) -> list[Finding]:
    """Within one sample, technical replicates are numbered 1..n with no gaps.

    A sample whose only row says 'technical replicate 3', or that jumps 1,2,4, is using the column
    to tell rows apart rather than to count re-injections of the same material. The common form is
    a labelled experiment where the channels of one run get replicate 1..n: those rows are
    different samples measured together, not the same sample measured repeatedly.
    """
    if not sdrf.all_keys_for_name(REPLICATE_COLUMN) or not sdrf.all_keys_for_name(SOURCE_COLUMN):
        return []
    by_source: dict[str, list[str]] = defaultdict(list)
    for row in sdrf.rows:
        by_source[_row_value(sdrf, row, SOURCE_COLUMN)].append(_row_value(sdrf, row, REPLICATE_COLUMN))
    offenders = []
    for source, values in by_source.items():
        numbers = sorted({int(v) for v in values if v.isdigit()})
        if numbers and numbers != list(range(1, len(numbers) + 1)):
            offenders.append((source, numbers))
    if not offenders:
        return []
    shown = "; ".join(f"{s!r} has {n}" for s, n in offenders[:3])
    return [
        Finding(
            "technical-replicate-not-contiguous",
            f"{len(offenders)} sample(s) number technical replicates with a gap or not from 1 "
            f"({shown}{'; ...' if len(offenders) > 3 else ''}); within one sample they run 1..n",
            REPLICATE_COLUMN,
        )
    ]


def check_technical_replicates_have_distinct_files(sdrf: SDRFFile) -> list[Finding]:
    """A sample with n technical replicates was acquired into n distinct files.

    Re-injecting a sample writes another raw file, so replicate indices and files go together.
    When one file carries several replicate numbers for the same sample, the column is being used
    to separate rows that share a run -- the labelled channels of a plex, typically, which are
    different samples rather than repeated measurements of one.
    """
    needed = (REPLICATE_COLUMN, SOURCE_COLUMN, DATA_FILE_COLUMN)
    if any(not sdrf.all_keys_for_name(name) for name in needed):
        return []
    by_source: dict[str, tuple[set[str], set[str]]] = defaultdict(lambda: (set(), set()))
    for row in sdrf.rows:
        files, replicates = by_source[_row_value(sdrf, row, SOURCE_COLUMN)]
        files.add(_row_value(sdrf, row, DATA_FILE_COLUMN))
        replicates.add(_row_value(sdrf, row, REPLICATE_COLUMN))
    offenders = [(s, len(r), len(f)) for s, (f, r) in by_source.items() if len(r) > len(f)]
    if not offenders:
        return []
    shown = "; ".join(f"{s!r}: {r} replicates across {f} file(s)" for s, r, f in offenders[:3])
    return [
        Finding(
            "technical-replicates-share-a-file",
            f"{len(offenders)} sample(s) claim more technical replicates than they have data files "
            f"({shown}{'; ...' if len(offenders) > 3 else ''}); rows sharing one run are usually "
            "channels of a plex, which are separate samples",
            REPLICATE_COLUMN,
        )
    ]


def check_one_technical_replicate_per_file(sdrf: SDRFFile) -> list[Finding]:
    """Every row of one data file carries the same technical replicate.

    A technical replicate is a re-injection, so it is a property of the run: the light and heavy
    channels of one SILAC run, or the channels of one plex, were injected together. Different
    values within one file usually mean the column is being used to keep two rows of a shared
    sample apart; quantms' converter (parse_sdrf convert-openms) refuses such a file.
    """
    if not sdrf.all_keys_for_name(REPLICATE_COLUMN) or not sdrf.all_keys_for_name(DATA_FILE_COLUMN):
        return []
    has_technology = bool(sdrf.all_keys_for_name(TECHNOLOGY_COLUMN))
    by_file: dict[str, set[str]] = defaultdict(set)
    for row in sdrf.rows:
        # an affinity assay (SomaScan .adat, Olink .npx) holds every sample in one data file;
        # its replicate column numbers samples, not injections
        if has_technology and "mass spectrometry" not in _row_value(sdrf, row, TECHNOLOGY_COLUMN).lower():
            continue
        by_file[_row_value(sdrf, row, DATA_FILE_COLUMN)].add(_row_value(sdrf, row, REPLICATE_COLUMN))
    offenders = sorted((f, sorted(v)) for f, v in by_file.items() if len(v) > 1)
    if not offenders:
        return []
    shown = "; ".join(f"{f!r} has {v}" for f, v in offenders[:3])
    return [
        Finding(
            "technical-replicate-varies-within-file",
            f"{len(offenders)} data file(s) carry more than one technical replicate value "
            f"({shown}{'; ...' if len(offenders) > 3 else ''}); every row of one run shares its "
            "injection, so give a sample that two runs share one source name per run instead",
            REPLICATE_COLUMN,
        )
    ]


def check_row_coordinate_unique(sdrf: SDRFFile) -> list[Finding]:
    """(source name, biological replicate, technical replicate, fraction identifier, label) is unique.

    Two rows sharing all five describe the same measurement of the same material twice, so one of
    the five is carrying the wrong value. Missing columns default to '1' (label: empty), which is
    what a file that omits them means.

    The label is part of the identity, as in the community review gate: the light and heavy
    populations of one pulsed (dynamic) SILAC culture, or the channels of one multiplexed run,
    share source, replicates and fraction legitimately (#102). Two rows of one label channel at
    the same coordinate are still a repeated measurement, as are label-free duplicates.
    """
    if not sdrf.all_keys_for_name(SOURCE_COLUMN):
        return []
    seen: Counter[tuple[str, ...]] = Counter()
    for row in sdrf.rows:
        seen[(
            _row_value(sdrf, row, SOURCE_COLUMN),
            _row_value(sdrf, row, BIO_REPLICATE_COLUMN, "1") or "1",
            _row_value(sdrf, row, REPLICATE_COLUMN, "1") or "1",
            _row_value(sdrf, row, FRACTION_COLUMN, "1") or "1",
            _row_value(sdrf, row, LABEL_COLUMN, "").strip().lower(),
        )] += 1
    collisions = {k: n for k, n in seen.items() if n > 1}
    if not collisions:
        return []
    shown = "; ".join(f"{k[0]!r} (bio {k[1]}, tech {k[2]}, fraction {k[3]}"
                      f"{f', label {k[4]}' if k[4] else ''}) x{n}"
                      for k, n in list(collisions.items())[:2])
    return [
        Finding(
            "duplicate-row-coordinate",
            f"{sum(collisions.values()) - len(collisions)} row(s) repeat a coordinate that must be "
            f"unique: {shown}{'; ...' if len(collisions) > 2 else ''}",
            SOURCE_COLUMN,
        )
    ]


def check_characteristics_are_bare(sdrf: SDRFFile) -> list[Finding]:
    """characteristics[...] carries a bare value, never an NT=/AC= pair.

    A sample property is written as the ontology label on its own ('HeLa', 'colon'), or as the
    identifier itself where the column is an accession ('CVCL_0030' in
    characteristics[cellosaurus accession]). The NT=<label>;AC=<accession> form belongs to
    comment[...] columns. Structured sample properties that legitimately carry keys -- SN= for
    pooled sample, CT=/QY=/PS=/AC=/CN=/CV= for spiked compound -- are not such a pair. In spiked
    compound AC= is a spiked protein's UniProt accession (SAMPLE-GUIDELINES.adoc, Spiked-in
    Samples), so that column is checked for an NT= key only.
    """
    findings = []
    for index, column in enumerate(sdrf.columns):
        name = column.raw_name.strip().lower()
        if not name.startswith("characteristics["):
            continue
        spiked = name == SPIKED_COMPOUND_COLUMN
        pattern = SPIKED_NT_KEY_RE if spiked else NT_AC_RE
        offenders = sorted(
            v.strip() for v in sdrf.unique_values(sdrf.key_for_column(index))
            if pattern.search(v)
        )
        if offenders:
            shown = ", ".join(repr(o[:48]) for o in offenders[:2])
            more = ", ..." if len(offenders) > 2 else ""
            if spiked:
                message = (f"{len(offenders)} value(s) carry an NT= key ({shown}{more}); spiked "
                           "compound has no NT= key, the compound name is CN=")
            else:
                message = (f"{len(offenders)} value(s) written as an NT=/AC= pair ({shown}{more}); "
                           "a sample property is the bare label, or the accession alone where the "
                           "column is an accession")
            findings.append(Finding("characteristics-uses-nt-ac", message, column.raw_name))
    return findings


def check_one_biological_replicate_per_source(sdrf: SDRFFile) -> list[Finding]:
    """One source name identifies one biological sample, so its biological replicate is constant.

    Independent biological replicates are distinct biological samples and need distinct source
    names; technical replicates and fractions of one biological sample share its source name and
    differ in `comment[technical replicate]` or `comment[fraction identifier]`. Rows with an empty
    source name (unused multiplex channels) are ignored.
    """
    if not sdrf.all_keys_for_name(SOURCE_COLUMN) or not sdrf.all_keys_for_name(BIO_REPLICATE_COLUMN):
        return []
    by_source: dict[str, set[str]] = defaultdict(set)
    for row in sdrf.rows:
        source = _row_value(sdrf, row, SOURCE_COLUMN)
        bio_rep = _row_value(sdrf, row, BIO_REPLICATE_COLUMN)
        if source and bio_rep:
            by_source[source].add(bio_rep)
    offenders = sorted((s, sorted(v)) for s, v in by_source.items() if len(v) > 1)
    if not offenders:
        return []
    shown = "; ".join(f"{s!r} has biological replicates {v}" for s, v in offenders[:3])
    return [
        Finding(
            "source-spans-biological-replicates",
            f"{len(offenders)} source name(s) carry more than one biological replicate value "
            f"({shown}{'; ...' if len(offenders) > 3 else ''}); give independent biological "
            "replicates distinct source names, or keep one biological replicate if the runs are "
            "technical repeats of the same sample",
            SOURCE_COLUMN,
        )
    ]


def check_technical_replicates_share_source(sdrf: SDRFFile) -> list[Finding]:
    """Technical re-injections of one biological sample share a single source name.

    Minting a fresh source name per LC-MS technical replicate (`Sample1_techrep1`,
    `Sample1_techrep2`, `Sample1_inj1`, `Sample1_inj2`) while leaving `comment[technical replicate]`
    at 1 hides repeated measurements from downstream quantitative models (SDRF-Proteomics §Sample
    technical and biological replicates). Consolidate them under one `source name` and distinguish
    runs via `assay name`, `comment[technical replicate]` 1..n, and `comment[data file]`.
    """
    if not sdrf.all_keys_for_name(SOURCE_COLUMN):
        return []
    has_tech_col = bool(sdrf.all_keys_for_name(REPLICATE_COLUMN))
    grouped: dict[tuple[str, str], set[str]] = defaultdict(set)
    stem_display: dict[str, str] = {}
    for row in sdrf.rows:
        source = _row_value(sdrf, row, SOURCE_COLUMN)
        if not source:
            continue
        match = TECH_REP_SOURCE_RE.match(source)
        if not match:
            continue
        tech_rep = _row_value(sdrf, row, REPLICATE_COLUMN, "1") or "1" if has_tech_col else "1"
        if tech_rep != "1":
            continue
        stem = match.group("stem")
        stem_key = stem.lower()
        stem_display.setdefault(stem_key, stem)
        bio_rep = (_row_value(sdrf, row, BIO_REPLICATE_COLUMN, "1") or "1").lower()
        grouped[(stem_key, bio_rep)].add(source)
    offenders = [
        (stem_display[stem_key], sorted(sources))
        for (stem_key, _bio), sources in sorted(grouped.items())
        if len(sources) > 1
    ]
    if not offenders:
        return []
    shown = "; ".join(f"{stem!r} split into {srcs[:3]}" for stem, srcs in offenders[:2])
    return [
        Finding(
            "technical-replicates-split-across-sources",
            f"{len(offenders)} biological sample(s) split technical replicates across separate "
            f"source names ({shown}{'; ...' if len(offenders) > 2 else ''}); share one source name "
            f"and number {REPLICATE_COLUMN} 1..n instead",
            SOURCE_COLUMN,
        )
    ]


def check_factor_values_informative(sdrf: SDRFFile) -> list[Finding]:
    """A declared factor value[...] column must distinguish compared conditions, not carry a constant or placeholder.

    A factor column filled exclusively with reserved words (`not available` / `not applicable`), or
    carrying the exact same value across every sample of a multi-sample study, defines no contrast:
    either omit the factor column on a single-condition dataset or encode the actual compared groups.
    """
    distinct_sources = {
        _row_value(sdrf, row, SOURCE_COLUMN)
        for row in sdrf.rows
        if _row_value(sdrf, row, SOURCE_COLUMN)
    }
    findings: list[Finding] = []
    reserved = {w.lower() for w in RESERVED_WORDS}
    for index, column in enumerate(sdrf.columns):
        if not column.raw_name.strip().lower().startswith("factor value["):
            continue
        key = sdrf.key_for_column(index)
        values = [
            row.get(key, "").strip()
            for row in sdrf.rows
            if (not distinct_sources or _row_value(sdrf, row, SOURCE_COLUMN)) and row.get(key, "").strip()
        ]
        if not values:
            continue
        distinct = sorted(set(values))
        if all(v.lower() in reserved for v in distinct):
            findings.append(
                Finding(
                    "reserved-only-factor-value",
                    f"carries only reserved word(s) ({', '.join(repr(v) for v in distinct)}); "
                    "a factor value column must encode the compared experimental groups or be omitted",
                    column.raw_name,
                )
            )
        elif len(distinct_sources) >= 2 and len(distinct) == 1:
            findings.append(
                Finding(
                    "constant-factor-value",
                    f"every sample carries the same value ({distinct[0]!r}); a factor value column "
                    "must vary across compared groups (omit it on a single-condition study)",
                    column.raw_name,
                )
            )
    return findings


def _major(version: str) -> int | None:
    match = VERSION_MAJOR_RE.match(version.strip().lower())
    return int(match.group(1)) if match else None


def check_legacy_format(sdrf: SDRFFile) -> list[Finding]:
    """SDRF 1.x / lesSDRF forms that 2.0.0 replaced, each reported with its 2.0.0 spelling.

    One finding per column or per distinct value, never per row. Covers a 1.x specification
    version (v1.1.0 and v1.2.0 were pre-releases of 2.0.0), a core template (base,
    sample-metadata, ms-proteomics) declared at 1.x, columns no 2.0.0 template defines whose
    content has a 2.0.0 home, and key=value values written as a python list (TA=['C']).
    """
    findings: list[Finding] = []
    for index, column in enumerate(sdrf.columns):
        name = column.raw_name.strip().lower()
        values = {v.strip() for v in sdrf.unique_values(sdrf.key_for_column(index))}
        if name in LEGACY_COLUMNS:
            findings.append(Finding(
                "legacy-format",
                f"{column.raw_name} is an SDRF 1.x column that no 2.0.0 template defines; "
                f"record it in {LEGACY_COLUMNS[name]}",
                column.raw_name,
            ))
        if column.col_type == "comment" and column.inner_name.lower() == "sdrf version":
            for value in sorted(v for v in values if _major(v) is not None and _major(v) < 2):
                findings.append(Finding(
                    "legacy-format",
                    f"declares {value!r}; declare v2.0.0 (v1.1.0 and v1.2.0 were pre-releases "
                    "of 2.0.0, and 2.0.0 rules apply whatever is declared)",
                    column.raw_name,
                ))
        if column.col_type == "comment" and column.inner_name.lower() == "sdrf template":
            for value in sorted(values):
                template = parse_template_value(value)
                major = _major(template.vv)
                if template.nt.strip().lower() in CORE_TEMPLATES and major is not None and major < 2:
                    findings.append(Finding(
                        "legacy-format",
                        f"declares the core template {value!r}; the core templates are 2.0.0, "
                        f"declare {template.nt.strip().lower()} v2.0.0 (other templates keep their "
                        "own version, e.g. human v1.1.0)",
                        column.raw_name,
                    ))
        if is_literal_column(column.raw_name):
            continue  # names and file names are text, not key=value lists
        for value in sorted(values):
            lists = list(PY_LIST_KEY_RE.finditer(value))
            if not lists:
                continue
            fixed = value
            for match in reversed(lists):
                items = [i.strip().strip("'\"").strip() for i in match.group("items").split(",")]
                items = [i for i in items if i]
                start = match.start("key")
                replacement = f"{match.group('key')}={','.join(items)}" if items else ""
                fixed = fixed[:start] + replacement + fixed[match.end():]
            fixed = ";".join(p for p in (p.strip() for p in fixed.split(";")) if p)
            findings.append(Finding(
                "legacy-format",
                f"{value!r} writes a key as a python list; 2.0.0 writes the values bare and "
                f"comma-separated: {fixed!r}",
                column.raw_name,
            ))
    return findings


CHECKS = (
    check_single_acquisition_method,
    check_template_declaration_constant,
    check_one_template_per_cell,
    check_template_matches_acquisition,
    check_factor_values_last,
    check_reserved_words_allowed,
    check_reserved_word_case,
    check_one_biological_replicate_per_source,
    check_technical_replicates_share_source,
    check_technical_replicate_indices,
    check_technical_replicates_have_distinct_files,
    check_one_technical_replicate_per_file,
    check_row_coordinate_unique,
    check_characteristics_are_bare,
    check_factor_values_informative,
    check_legacy_format,
)


def check_structure(source: str | Path | SDRFFile) -> list[Finding]:
    """Run every structural check. An empty list means the file satisfies all of them."""
    sdrf = source if isinstance(source, SDRFFile) else parse_sdrf(source)
    return [finding for check in CHECKS for finding in check(sdrf)]
