"""Programmatic auto-fixer for common SDRF errors.

Implements the 10 error patterns from sdrf-fix SKILL.md as deterministic
transformations. Does NOT fix ontology terms requiring human judgment.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tools.column_ontology_map import (
    UNIMOD_BY_NAME,
    UNIMOD_KNOWN,
    UNIMOD_SWAPS,
    WRONG_RESERVED,
    get_ontologies_for_column,
)

RESERVED_SENTINELS = {"not available", "not applicable"}
from tools.sdrf_parser import SDRFFile, parse_sdrf, parse_modification, parse_template_value
from tools.structure import is_literal_column


# ---------------------------------------------------------------------------
# Fix record
# ---------------------------------------------------------------------------

@dataclass
class FixRecord:
    """A single fix applied to the SDRF."""
    row: int | str   # 1-indexed row number or "all"
    column: str
    old_value: str
    new_value: str
    reason: str
    pattern: str     # which error pattern (e.g. "unimod_swap")


@dataclass
class FixReport:
    """Summary of all fixes applied."""
    file_path: str | None
    fixes: list[FixRecord] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # things not auto-fixed

    @property
    def total_fixes(self) -> int:
        return len(self.fixes)

    def by_pattern(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for f in self.fixes:
            counts[f.pattern] = counts.get(f.pattern, 0) + 1
        return counts

    def changelog(self) -> str:
        lines = ["Changes Applied:"]
        for fix in self.fixes:
            lines.append(f"  Row {fix.row}, {fix.column}:")
            lines.append(f"    OLD: {fix.old_value}")
            lines.append(f"    NEW: {fix.new_value}")
            lines.append(f"    FIX: {fix.reason}")
            lines.append("")

        counts = self.by_pattern()
        parts = [f"{v} {k}" for k, v in sorted(counts.items(), key=lambda x: -x[1])]
        lines.append(f"Summary: {self.total_fixes} fixes applied ({', '.join(parts)})")

        if self.skipped:
            lines.append(f"\nSkipped (manual review needed): {len(self.skipped)}")
            for s in self.skipped:
                lines.append(f"  - {s}")

        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Pattern fixers
# ---------------------------------------------------------------------------

_AGE_RE = re.compile(r"^(\d+)\s*(years?|months?|weeks?|days?|yo|y\.?o\.?)$", re.I)
_AGE_UNIT_MAP = {
    "year": "Y", "years": "Y", "y": "Y", "yo": "Y", "y.o.": "Y",
    "month": "M", "months": "M", "m": "M",
    "week": "W", "weeks": "W", "w": "W",
    "day": "D", "days": "D", "d": "D",
}

_PYTHON_ARTIFACT_RE = re.compile(r"^\[?['\"](.+?)['\"]\]?$")

# Acquisition method must be a descendant of PRIDE:0000659, encoded as the OLS label
# written as-is plus its accession (NT=<OLS label>;AC=PRIDE:...). See the SDRF spec's
# proteomics-data-acquisition-method policy.
_DDA_DIA_FIXES = {
    "data-dependent acquisition": "NT=Data-dependent acquisition;AC=PRIDE:0000627",
    "data-independent acquisition": "NT=Data-independent acquisition;AC=PRIDE:0000450",
    "data-independent": "NT=Data-independent acquisition;AC=PRIDE:0000450",
    "data-dependent": "NT=Data-dependent acquisition;AC=PRIDE:0000627",
    "dda": "NT=Data-dependent acquisition;AC=PRIDE:0000627",
    "dia": "NT=Data-independent acquisition;AC=PRIDE:0000450",
    "prm": "NT=Parallel reaction monitoring;AC=PRIDE:0000629",
    "parallel reaction monitoring": "NT=Parallel reaction monitoring;AC=PRIDE:0000629",
    "srm": "NT=Selected reaction monitoring;AC=PRIDE:0000630",
    "mrm": "NT=Selected reaction monitoring;AC=PRIDE:0000630",
    "selected reaction monitoring": "NT=Selected reaction monitoring;AC=PRIDE:0000630",
}


# TS (target site) and CS (cleavage site) values are regular expressions, so TS=[ST]P and
# CS=[K](?!P) are bracket classes, not lists; the list must also be the key's whole value.
_KV_LIST_RE = re.compile(r"(\b(?![TtCc][Ss]=)[A-Za-z]{2,3})=\[([^\]]*)\](?=\s*(?:;|$))")
_ACC_UNDERSCORE_RE = re.compile(r"(AC=)([A-Za-z]+)_([0-9]+)")
_BARE_ACC_RE = re.compile(r"(AC=)(\d+)(?=;|$)")


def _fix_kv_python_artifact(value: str) -> tuple[str | None, str]:
    """Strip Python list syntax from inside a key=value cell, e.g. TA=['C'] -> TA=C.

    _fix_python_artifacts only matches a cell that is entirely a Python literal, so an
    artifact embedded in a key=value string (the common case for TA=/PP=) slips past it.
    """
    if "=[" not in value:
        return None, ""

    def repl(m: re.Match) -> str:
        items = re.findall(r"[^,'\"\s]+", m.group(2))
        return f"{m.group(1)}={','.join(items)}" if items else m.group(0)

    fixed = _KV_LIST_RE.sub(repl, value)
    if fixed != value:
        return fixed, "Stripped Python list syntax from a key=value field"
    return None, ""


def _fix_quoted_cell(value: str) -> tuple[str | None, str]:
    """Unwrap a cell that a CSV writer quoted, e.g. \"NT=Trypsin;AC=MS:1001251\"."""
    v = value.strip()
    if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" and "=" in v:
        return v[1:-1], "Removed the quote characters a CSV writer left around the value"
    return None, ""


def _fix_accession_separator(value: str) -> tuple[str | None, str]:
    """An accession separates prefix and id with a colon: PRIDE_0000568 -> PRIDE:0000568."""
    fixed = _ACC_UNDERSCORE_RE.sub(r"\1\2:\3", value)
    if fixed != value:
        return fixed, "Accession uses ':' between prefix and id, not '_'"
    return None, ""


def _fix_sentinel_kv(value: str) -> tuple[str | None, str]:
    """A reserved word is written bare, never wrapped: NT=not applicable;AC=not available."""
    kv = {}
    for part in value.split(";"):
        if "=" not in part:
            return None, ""
        k, v = part.split("=", 1)
        kv[k.strip().upper()] = v.strip()
    if set(kv) == {"NT", "AC"} and kv["NT"].lower() in RESERVED_SENTINELS \
       and kv["AC"].lower() in RESERVED_SENTINELS:
        return kv["NT"].lower(), "Reserved word must be written bare, not wrapped in NT=/AC="
    return None, ""


def _fix_bare_accession(value: str, inner_name: str) -> tuple[str | None, str]:
    """Restore the ontology prefix on a bare numeric accession: AC=1001251 -> AC=MS:1001251.

    The prefix comes from the column's expected ontology, so it is only applied when the
    column maps to exactly one ontology; an ambiguous column is left alone.
    """
    onts = get_ontologies_for_column(inner_name)
    if len(onts) != 1:
        return None, ""
    fixed = _BARE_ACC_RE.sub(lambda m: f"{m.group(1)}{onts[0]}:{m.group(2)}", value)
    if fixed != value:
        return fixed, f"Restored the {onts[0]} prefix on a bare accession"
    return None, ""


# The spec writes these accession prefixes in capitals (README.adoc, "Table Cell values":
# UNIMOD:27, MS:1001251, PRIDE:0000627). Other prefixes keep their OLS spelling
# (NCBITaxon, ...), so only these are recased.
_ACC_PREFIX_CANON = {"unimod": "UNIMOD", "ms": "MS", "pride": "PRIDE"}
_ACC_PREFIX_RE = re.compile(r"(\bAC=)([A-Za-z]+)(?=:)")


def _fix_accession_prefix_case(value: str) -> tuple[str | None, str]:
    """The accession prefix is written in capitals: AC=Unimod:4 -> AC=UNIMOD:4."""
    def repl(m: re.Match) -> str:
        return m.group(1) + _ACC_PREFIX_CANON.get(m.group(2).lower(), m.group(2))

    fixed = _ACC_PREFIX_RE.sub(repl, value)
    if fixed != value:
        return fixed, "Accession prefix is written in capitals (e.g. UNIMOD:, MS:, PRIDE:)"
    return None, ""


_KV_PART_RE = re.compile(r"^\s*([A-Za-z]{2,3})\s*=")


def _fix_kv_key_order(value: str) -> tuple[str | None, str]:
    """Key=value cells put NT first, AC second, then the other keys in their original order:
    AC=UNIMOD:4;NT=Carbamidomethyl;TA=C -> NT=Carbamidomethyl;AC=UNIMOD:4;TA=C.

    Only a cell whose every part is KEY=value with exactly one NT (and at most one AC) is
    reordered; anything else is left alone.
    """
    if "=" not in value:
        return None, ""
    parts = value.split(";")
    keys = []
    for part in parts:
        m = _KV_PART_RE.match(part)
        if not m:
            return None, ""
        keys.append(m.group(1).upper())
    if keys.count("NT") != 1 or keys.count("AC") > 1:
        return None, ""
    lead = [parts[keys.index("NT")]]
    if "AC" in keys:
        lead.append(parts[keys.index("AC")])
    rest = [p for p, k in zip(parts, keys) if k not in ("NT", "AC")]
    fixed = ";".join(lead + rest)
    if fixed != value:
        return fixed, "Key=value order is NT first, then AC, then the other keys"
    return None, ""


def _fix_unimod_swap(mod_str: str) -> tuple[str | None, str]:
    """Fix UNIMOD accession swaps. Returns (fixed_str, reason) or (None, "")."""
    mod = parse_modification(mod_str)
    if not mod.ac:
        return None, ""

    key = (mod.ac.upper(), mod.nt.strip())
    swap = UNIMOD_SWAPS.get(key)
    if swap:
        correct_ac, correct_name = swap
        fixed = mod_str.replace(f"AC={mod.ac}", f"AC={correct_ac}")
        reason = (f"{mod.ac} is {UNIMOD_KNOWN.get(mod.ac.upper(), '?')}, not {mod.nt}. "
                  f"Correct accession is {correct_ac}")
        return fixed, reason

    # Check accession is known but name doesn't match
    known = UNIMOD_KNOWN.get(mod.ac.upper())
    if known and known.lower() != mod.nt.strip().lower():
        # Prefer correcting the accession when the name is itself a known UNIMOD
        # label: NT=Propionamide;AC=UNIMOD:374 is a mistyped accession
        # (UNIMOD:24), not a request to relabel the mod as Dehydro.
        by_name = UNIMOD_BY_NAME.get(mod.nt.strip().lower())
        if by_name:
            fixed = mod_str.replace(f"AC={mod.ac}", f"AC={by_name}")
            reason = (f"{mod.ac} is {known}, not {mod.nt}. "
                      f"Correct accession is {by_name}")
            return fixed, reason
        fixed = mod_str.replace(f"NT={mod.nt}", f"NT={known}")
        reason = f"{mod.ac} = {known}, not {mod.nt}"
        return fixed, reason

    # Fix TA= -> PP= when TA holds only a position (any case) and there is no PP=;
    # a mix of residues and a position needs a second column, so it is left for review
    canonical = {"protein n-term": "Protein N-term", "protein c-term": "Protein C-term",
                 "any n-term": "Any N-term", "any c-term": "Any C-term"}
    position = canonical.get(" ".join((mod.ta or "").split()).lower())
    if position and not mod.pp:
        fixed = mod_str.replace(f"TA={mod.ta}", f"PP={position}")
        reason = "Positional parameter should use PP=, not TA="
        return fixed, reason

    return None, ""


def _fix_case(value: str, inner_name: str) -> tuple[str | None, str]:
    """Fix case issues."""
    if inner_name == "sex":
        # Compared stripped: whitespace is trimmed only later, and a padded ' Male ' or 'f '
        # must come out of one pass corrected, or a second pass would change it again
        stripped = value.strip()
        if stripped != stripped.lower() and stripped.lower() in ("male", "female", "not available", "not applicable"):
            return stripped.lower(), "Sex values must be lowercase"
        abbrev = {"f": "female", "m": "male"}.get(stripped.lower())
        if abbrev:
            return abbrev, f"Sex is written out ('{abbrev}'), not abbreviated as '{stripped}'"

    if inner_name == "organism" and value.strip().lower() not in RESERVED_SENTINELS:
        parts = value.split()
        if len(parts) >= 2:
            corrected = parts[0].capitalize() + " " + " ".join(p.lower() for p in parts[1:])
            if corrected != value:
                return corrected, "Organism follows binomial nomenclature (Genus species)"

    return None, ""


def _fix_reserved_words(value: str) -> tuple[str | None, str]:
    """Fix non-standard reserved words."""
    if value in WRONG_RESERVED:
        correct = WRONG_RESERVED[value]
        return correct, f"'{value}' is not a valid SDRF reserved word; use '{correct}'"
    stripped = value.strip()
    if stripped != stripped.lower() and stripped.lower() in RESERVED_SENTINELS:
        return stripped.lower(), "Reserved words must be lowercase"
    return None, ""


def _fix_python_artifacts(value: str) -> tuple[str | None, str]:
    """Fix Python/programming artifacts."""
    if value in ("nan", "NaN", "None", "null"):
        return "not available", f"'{value}' is a programming artifact; use 'not available'"

    if value == '""' or value == "''":
        return "not available", "Empty quoted string; use 'not available'"

    m = _PYTHON_ARTIFACT_RE.match(value)
    if m and (value.startswith("[") or value.startswith("'")):
        clean = m.group(1)
        return clean, f"Stripped Python list/string artifact from '{value}'"

    return None, ""


def _fix_age_format(value: str) -> tuple[str | None, str]:
    """Fix age format to standard {number}{unit}."""
    if value.lower() in ("not available", "not applicable"):
        return None, ""

    # Already correct format
    if re.match(r"^\d+[YMWD]$", value):
        return None, ""

    # Bare number -> assume years
    if re.match(r"^\d+$", value):
        return f"{value}Y", f"Age '{value}' needs unit suffix; assumed years"

    m = _AGE_RE.match(value)
    if m:
        number = m.group(1)
        unit_text = m.group(2).lower().rstrip(".")
        unit = _AGE_UNIT_MAP.get(unit_text, "Y")
        return f"{number}{unit}", f"Age format standardized from '{value}'"

    return None, ""


def _fix_dda_dia(value: str) -> tuple[str | None, str]:
    """Fix DDA/DIA terminology."""
    fixed = _DDA_DIA_FIXES.get(value.lower())
    if fixed and fixed != value:
        return fixed, "Standardized acquisition method to PRIDE NT+AC form (under PRIDE:0000659)"
    return None, ""


def _fix_characteristics_bare_label(value: str) -> tuple[str | None, str]:
    """Sample-metadata (characteristics) ontology values are written as the bare OLS label.

    Convert a pure ``NT=<label>;AC=<accession>`` pair to just ``<label>`` (e.g.
    ``NT=Homo sapiens;AC=NCBITaxon:9606`` -> ``Homo sapiens``). Only applied to
    ``characteristics[...]`` columns; ``comment[...]`` values keep the NT=;AC= form.
    Structured characteristics that carry qualifier keys (spiked compound CT=/QY=,
    pooled sample SN=, etc.) are left untouched, since they are not a plain NT/AC pair.
    """
    parts = [p for p in value.split(";") if p.strip()]
    kv: dict[str, str] = {}
    for p in parts:
        if "=" not in p:
            return None, ""  # already a bare label (or free text) -> leave it
        k, v = p.split("=", 1)
        kv[k.strip().upper()] = v.strip()
    if set(kv) != {"NT", "AC"} or not kv.get("NT"):
        return None, ""  # structured value (extra keys) -> keep as-is
    return kv["NT"], "characteristics value written as the bare ontology label (dropped NT=;AC=)"


def _fix_whitespace(value: str) -> tuple[str | None, str]:
    """Fix trailing/leading whitespace."""
    stripped = value.strip()
    if stripped != value:
        return stripped, "Trimmed whitespace"
    return None, ""


_CORE_TEMPLATES = ("base", "sample-metadata", "ms-proteomics")


def _legacy_declarations(sdrf: SDRFFile, rows: list[dict[str, str]]) -> list[str]:
    """Report 1.x version declarations without rewriting them.

    The spec asks for v2.0.0 in comment[sdrf version] and the core templates at 2.0.0
    (README.adoc, "Migrating from 1.x to 2.0.0"), but the declaration states which rules the
    file claims to follow, and validators warn on a 1.x one so that the rest of the migration
    gets done. Rewriting it would silence that warning without doing the migration, so it is
    left for review. Non-core templates (human v1.1.0, ...) are at 1.x legitimately.
    """
    notes: list[str] = []
    for i, col in enumerate(sdrf.columns):
        # Read the header as fix_sdrf writes it (lowercase, no pandas `.1` suffix), so a
        # repeated or capitalised declaration column is reported in the same run
        m = re.fullmatch(r"comment\[(sdrf version|sdrf template)\](?:\.\d+)?", col.raw_name.strip().lower())
        if not m:
            continue
        inner = m.group(1)
        key = sdrf.key_for_column(i)
        for value in dict.fromkeys(r.get(key, "").strip() for r in rows):
            if inner == "sdrf version":
                if re.match(r"^v?1\.", value, re.I):
                    notes.append(f"comment[sdrf version] declares {value}; SDRF 2.0.0 files declare "
                                 "v2.0.0 (update it once the file follows the 2.0.0 migration)")
                continue
            t = parse_template_value(value)
            if t.nt.lower() in _CORE_TEMPLATES and re.match(r"^v?1\.", t.vv.strip(), re.I):
                notes.append(f"comment[sdrf template] declares {value}; the core template "
                             f"{t.nt} is 2.0.0 in SDRF 2.0.0 (declare {t.nt} v2.0.0 once the "
                             "file follows the 2.0.0 migration)")
    return notes


# ---------------------------------------------------------------------------
# Main fixer
# ---------------------------------------------------------------------------

def fix_sdrf(source: str | Path) -> tuple[str, FixReport]:
    """Apply deterministic fixes to an SDRF file.

    Args:
        source: Path to SDRF file or raw TSV content.

    Returns:
        Tuple of (fixed TSV content, FixReport with changelog).
    """
    sdrf = parse_sdrf(source)
    report = FixReport(file_path=sdrf.path)

    # Work on a mutable copy of rows
    fixed_rows: list[dict[str, str]] = []
    for row in sdrf.rows:
        fixed_rows.append(dict(row))

    # Apply fixes per column
    for col_idx, col in enumerate(sdrf.columns):
        inner = col.inner_name.lower()
        col_key = sdrf.key_for_column(col_idx)

        for row_idx, row in enumerate(fixed_rows):
            value = row.get(col_key, "")
            if not value.strip():
                continue

            row_num = row_idx + 1  # 1-indexed

            # Apply fixes in priority order
            fixers = []

            # Pattern 0: characteristics ontology values -> bare OLS label.
            # Sample metadata uses the plain label; comment columns keep NT=;AC=.
            # Runs first so later fixes (e.g. case) act on the resulting label.
            if col.raw_name.strip().lower().startswith("characteristics["):
                fixers.append(("characteristics_bare_label", _fix_characteristics_bare_label))

            # Pattern 1: UNIMOD swaps (modification parameters)
            if inner == "modification parameters":
                fixers.append(("unimod_swap", _fix_unimod_swap))

            # Pattern 4: Python artifacts (all columns)
            fixers.append(("python_artifact", _fix_python_artifacts))

            # Pattern 3: Case normalization, after the artifact removal so that ['F'] becomes
            # female in one pass
            if inner in ("sex", "organism"):
                fixers.append(("case", lambda v, i=inner: _fix_case(v, i)))

            # Writer artifacts seen across the public corpus: a CSV writer's quotes, a
            # Python list left inside a key=value field, an accession joined with '_',
            # a reserved word wrapped in NT=/AC=, and a bare numeric accession.
            fixers.append(("quoted_cell", _fix_quoted_cell))
            # Literal columns (file names, source names, ...) never hold key=value data, so the
            # key=value rules leave them as written
            if not is_literal_column(col.raw_name):
                fixers.append(("kv_python_artifact", _fix_kv_python_artifact))
                fixers.append(("accession_separator", _fix_accession_separator))
                fixers.append(("sentinel_kv", _fix_sentinel_kv))
                fixers.append(("bare_accession", lambda v, i=inner: _fix_bare_accession(v, i)))
                fixers.append(("accession_prefix_case", _fix_accession_prefix_case))
                fixers.append(("kv_key_order", _fix_kv_key_order))

            # Pattern 5: Reserved words (all columns)
            fixers.append(("reserved_word", _fix_reserved_words))

            # Pattern 6: DDA/DIA terminology
            if inner == "proteomics data acquisition method":
                fixers.append(("dda_dia", _fix_dda_dia))

            # Pattern 7: Age format
            if inner == "age":
                fixers.append(("age_format", _fix_age_format))

            # Pattern 9: Whitespace (all columns)
            fixers.append(("whitespace", _fix_whitespace))

            for pattern_name, fixer in fixers:
                current = row[col_key]
                fixed, reason = fixer(current)
                if fixed is not None and fixed != current:
                    report.fixes.append(FixRecord(
                        row=row_num,
                        column=col.raw_name,
                        old_value=current,
                        new_value=fixed,
                        reason=reason,
                        pattern=pattern_name,
                    ))
                    row[col_key] = fixed

    # Also fix column name whitespace
    fixed_headers = []
    for col in sdrf.columns:
        col_key = sdrf.key_for_column(col.index)
        stripped = col.raw_name.strip()
        # pandas renames legitimately repeated columns (comment[modification parameters].1).
        # The suffix makes each copy a different column, so readers see only the first.
        de_suffixed = re.sub(r"(\])\.\d+$", r"\1", stripped)
        if de_suffixed != stripped:
            report.fixes.append(FixRecord(
                row="header",
                column=col.raw_name,
                old_value=stripped,
                new_value=de_suffixed,
                reason="Removed the pandas duplicate-column suffix; repeated columns are legal in SDRF",
                pattern="pandas_header_suffix",
            ))
            stripped = de_suffixed
        if stripped != stripped.lower():
            # Column names are case-sensitive and MUST be lowercase (README.adoc, Format rules)
            report.fixes.append(FixRecord(
                row="header",
                column=col.raw_name,
                old_value=stripped,
                new_value=stripped.lower(),
                reason="Column names must be lowercase",
                pattern="header_case",
            ))
            stripped = stripped.lower()
        if col.raw_name.strip() != col.raw_name:
            report.fixes.append(FixRecord(
                row="header",
                column=col.raw_name,
                old_value=col.raw_name,
                new_value=stripped,
                reason="Trimmed whitespace from column name",
                pattern="whitespace",
            ))
        fixed_headers.append(stripped)

    report.skipped.extend(_legacy_declarations(sdrf, fixed_rows))

    # Reconstruct TSV
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")

    # Write header using original column names (not disambiguated keys)
    writer.writerow(fixed_headers)

    # Write data rows — map from col_keys back to column order
    for row in fixed_rows:
        row_values = []
        for col_idx in range(len(sdrf.columns)):
            col_key = sdrf.key_for_column(col_idx)
            row_values.append(row.get(col_key, ""))
        writer.writerow(row_values)

    return output.getvalue(), report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Auto-fix common SDRF errors")
    parser.add_argument("sdrf_file", help="Path to .sdrf.tsv file")
    parser.add_argument("-o", "--output", help="Output path for fixed SDRF")
    args = parser.parse_args(argv)

    fixed_content, report = fix_sdrf(args.sdrf_file)
    print(report.changelog())

    if args.output:
        Path(args.output).write_text(fixed_content)
        print(f"\nFixed SDRF written to: {args.output}")
    else:
        print("\n--- Fixed SDRF ---")
        print(fixed_content)


if __name__ == "__main__":
    main()
