"""Ontology hallucination detector for SDRF files.

Programmatically verifies that ontology accessions in an SDRF file are real
and match their labels. Catches fabricated accessions, label-accession
mismatches, wrong ontology sources, and the well-known UNIMOD swap errors.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import requests

from tools.column_ontology_map import (
    COLUMN_ONTOLOGY_MAP,
    UNIMOD_BY_NAME,
    UNIMOD_KNOWN,
    UNIMOD_SWAPS,
    try_load_terms_tsv,
)
from tools.ols_client import OLSClient, OLSTerm, _labels_match
from tools.services import CellosaurusClient
from tools.unimod_obo import UnimodObo
from tools.sdrf_parser import (
    SDRFFile,
    parse_modification,
    parse_sdrf,
)


# Columns whose values are ALWAYS written as NT=<label>;AC=<accession>, even
# when a row carries a reserved word instead. Columns outside this set are
# dispatched on their actual values by _has_structured_values().
STRUCTURED_COLUMNS = frozenset({
    "instrument",
    "cleavage agent details",
    "label",
    "dissociation method",
})


# ---------------------------------------------------------------------------
# Report dataclasses
# ---------------------------------------------------------------------------

@dataclass
class VerifiedTerm:
    """A term that passed all checks."""
    column: str
    accession: str
    label: str
    ontology: str


@dataclass
class HallucinatedTerm:
    """An accession that does not exist in OLS."""
    column: str
    accession: str
    label: str
    rows: list[int]
    message: str = ""


@dataclass
class MismatchedTerm:
    """An accession that exists but has the wrong label."""
    column: str
    accession: str
    expected_label: str
    actual_label: str
    rows: list[int]
    message: str = ""


@dataclass
class WrongOntologyTerm:
    """A term from the wrong ontology for its column."""
    column: str
    accession: str
    label: str
    expected_ontologies: list[str]
    actual_ontology: str
    rows: list[int]


@dataclass
class UnimodSwap:
    """A known UNIMOD accession swap error."""
    column: str
    wrong_accession: str
    wrong_name_for_accession: str
    correct_accession: str
    correct_name: str
    rows: list[int]


@dataclass
class NotedTerm:
    """A value that is neither verified nor an issue: OLS was unreachable, or it has no term."""
    column: str
    label: str
    rows: list[int]
    reason: str = ""


@dataclass
class HallucinationReport:
    """Full report from hallucination detection."""
    file_path: str | None
    total_terms_checked: int = 0
    verified: list[VerifiedTerm] = field(default_factory=list)
    hallucinated: list[HallucinatedTerm] = field(default_factory=list)
    mismatched: list[MismatchedTerm] = field(default_factory=list)
    wrong_ontology: list[WrongOntologyTerm] = field(default_factory=list)
    unimod_swaps: list[UnimodSwap] = field(default_factory=list)
    # not issues: values that could not be checked, and cell lines Cellosaurus alone names
    unverified: list[NotedTerm] = field(default_factory=list)
    cellosaurus_only: list[NotedTerm] = field(default_factory=list)

    @property
    def total_issues(self) -> int:
        return (len(self.hallucinated) + len(self.mismatched)
                + len(self.wrong_ontology) + len(self.unimod_swaps))

    @property
    def is_clean(self) -> bool:
        return self.total_issues == 0

    def summary(self) -> str:
        lines = [
            f"Hallucination Report: {self.file_path or '<inline>'}",
            f"  Terms checked:     {self.total_terms_checked}",
            f"  Verified:          {len(self.verified)}",
            f"  Hallucinated:      {len(self.hallucinated)}",
            f"  Label mismatches:  {len(self.mismatched)}",
            f"  Wrong ontology:    {len(self.wrong_ontology)}",
            f"  UNIMOD swaps:      {len(self.unimod_swaps)}",
            f"  Cellosaurus only:  {len(self.cellosaurus_only)}",
            f"  Unverified:        {len(self.unverified)}",
            f"  Status:            {'CLEAN' if self.is_clean else 'ISSUES FOUND'}",
        ]
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Accession extraction
# ---------------------------------------------------------------------------

_ACCESSION_RE = re.compile(
    r"\b([A-Z]+(?:Taxon)?):(\d{1,10})\b"
)


def _extract_accession_label_pairs(value: str, column_inner: str) -> list[tuple[str, str]]:
    """Extract (accession, label) pairs from a cell value.

    For modification parameters, parse the NT/AC structure.
    For instrument/cleavage agent, parse AC/NT structure.
    For other columns, the value IS the label and we look for accessions elsewhere.
    """
    pairs: list[tuple[str, str]] = []

    if column_inner in ("modification parameters",):
        mod = parse_modification(value)
        if mod.ac:
            pairs.append((mod.ac, mod.nt))
        return pairs

    if column_inner in ("instrument", "cleavage agent details"):
        from tools.sdrf_parser import parse_instrument
        inst = parse_instrument(value)
        if inst.ac:
            pairs.append((inst.ac, inst.nt))
        return pairs

    # For ontology-controlled columns, the value is the label
    # We don't have the accession in the cell value itself for most columns
    # (organism, disease, tissue, cell type are just labels)
    return pairs


# ---------------------------------------------------------------------------
# UNIMOD-specific checks
# ---------------------------------------------------------------------------

def _check_unimod_swap(accession: str, name: str) -> UnimodSwap | None:
    """Check if this is a known UNIMOD swap error."""
    key = (accession.upper(), name.strip())
    swap = UNIMOD_SWAPS.get(key)
    if swap:
        return UnimodSwap(
            column="",  # filled by caller
            wrong_accession=accession,
            wrong_name_for_accession=name,
            correct_accession=swap[0],
            correct_name=swap[1],
            rows=[],  # filled by caller
        )

    # Also check: accession is known and name doesn't match. Compared with the
    # tolerant matcher, because the corpus legitimately writes one modification
    # several ways -- "TMT" for TMT6plex, "Deamidation" for Deamidated -- and
    # strict equality reported each of those as a swap.
    known_name = UNIMOD_KNOWN.get(accession.upper())
    if known_name and not _modification_label_matches(name, known_name, accession):
        # Which half is the typo? If the name is itself a known UNIMOD label,
        # the accession is what is wrong -- NT=Propionamide;AC=UNIMOD:374 means
        # UNIMOD:24, not a request to relabel the mod as Dehydro. This is the
        # same rule the hardcoded UNIMOD_SWAPS entries encode: the name is what
        # a curator or a search tool supplies, the accession is the half that
        # gets guessed. When the name is unrecognised, keep the accession and
        # correct the name, as before.
        by_name = UNIMOD_BY_NAME.get(name.strip().lower())
        return UnimodSwap(
            column="",
            wrong_accession=accession,
            wrong_name_for_accession=name,
            correct_accession=by_name or accession,
            correct_name=name.strip() if by_name else known_name,
            rows=[],
        )
    return None


# positions of a modification (PP= values other than Anywhere), compared case-insensitively
_POSITIONS = {"protein n-term", "protein c-term", "any n-term", "any c-term"}


def _check_modification_cell(
    value: str, column_name: str, row_indices: list[int]
) -> tuple[list[VerifiedTerm], list[UnimodSwap], list[str]]:
    """Check a modification parameter value for UNIMOD issues.

    Returns (verified_terms, swaps, warnings).
    """
    mod = parse_modification(value)
    verified: list[VerifiedTerm] = []
    swaps: list[UnimodSwap] = []
    warnings: list[str] = []

    if not mod.ac:
        return verified, swaps, warnings

    # Check MT= value
    if mod.mt and mod.mt not in ("Fixed", "Variable"):
        warnings.append(
            f"MT= should be 'Fixed' or 'Variable', got '{mod.mt}'"
        )

    # Check TA= vs PP=: TA holds residues (or the Unimod site N-term/C-term), PP the position
    positions = [t.strip() for t in (mod.ta or "").split(",")
                 if " ".join(t.split()).lower() in _POSITIONS]
    if positions:
        if len(positions) == len([t for t in mod.ta.split(",") if t.strip()]) and not mod.pp:
            warnings.append(
                f"TA='{mod.ta}' looks like a positional parameter; use PP= instead"
            )
        else:
            warnings.append(
                f"TA='{mod.ta}' mixes residues or PP= with a position ({', '.join(positions)}); "
                "write the residues in TA= and the position in PP=, one column per position"
            )

    # UNIMOD swap check (offline, no API needed)
    swap = _check_unimod_swap(mod.ac, mod.nt)
    if swap:
        swap.column = column_name
        swap.rows = row_indices
        swaps.append(swap)
    elif mod.ac.upper().startswith("UNIMOD:"):
        known = UNIMOD_KNOWN.get(mod.ac.upper())
        if known and known.lower() == mod.nt.lower():
            verified.append(VerifiedTerm(
                column=column_name,
                accession=mod.ac,
                label=mod.nt,
                ontology="UNIMOD",
            ))

    return verified, swaps, warnings


# ---------------------------------------------------------------------------
# Main detection logic
# ---------------------------------------------------------------------------

def detect_hallucinations(
    source: str | Path,
    ols_client: OLSClient | None = None,
    verify_online: bool = True,
    spec_path: str | Path | None = None,
    cellosaurus_client: CellosaurusClient | None = None,
    unimod: UnimodObo | None = None,
) -> HallucinationReport:
    """Detect ontology hallucinations in an SDRF file.

    Args:
        source: Path to SDRF file or raw TSV content.
        ols_client: OLS client instance (created if None and verify_online=True).
        verify_online: Whether to verify accessions against OLS API.
        spec_path: Path to TERMS.tsv for column-ontology mappings.
        cellosaurus_client: Cellosaurus client for cell lines OLS has no term for (created if
            None and verify_online=True).
        unimod: UNIMOD names from unimod.org, consulted for UNIMOD accessions OLS does not
            carry (created if None, verify_online=True and no ols_client was given).

    Returns:
        HallucinationReport with all findings.
    """
    sdrf = parse_sdrf(source) if isinstance(source, (str, Path)) else source

    report = HallucinationReport(file_path=sdrf.path if isinstance(sdrf, SDRFFile) else None)

    # Load column->ontology mappings
    ont_map = COLUMN_ONTOLOGY_MAP.copy()
    if spec_path:
        # Resolved via resolve_terms_tsv, so a bundled spec is found whatever the cwd.
        loaded = try_load_terms_tsv(spec_path)
        if loaded:
            ont_map.update(loaded)

    if verify_online and ols_client is None:
        ols_client = OLSClient()
        if unimod is None:
            unimod = UnimodObo()
    if verify_online and cellosaurus_client is None:
        cellosaurus_client = CellosaurusClient()

    # Process each column (use disambiguated col_keys for row access)
    for i, col in enumerate(sdrf.columns):
        inner = col.inner_name.lower()
        expected_onts = ont_map.get(inner, [])
        col_key = sdrf.key_for_column(i)

        if inner == "spiked compound":
            # its AC= is a spiked protein's UniProt accession, which OLS does not serve
            continue
        if inner == "modification parameters":
            _check_modification_column(sdrf, col_key, report,
                                       ols_client, verify_online, unimod)
        elif inner in STRUCTURED_COLUMNS or _has_structured_values(sdrf, col_key):
            _check_structured_column(sdrf, col_key, inner, expected_onts,
                                     report, ols_client, verify_online)
        elif expected_onts:
            _check_ontology_column(sdrf, col_key, inner, expected_onts,
                                   report, ols_client, verify_online, cellosaurus_client)

    return report


def _has_structured_values(sdrf: SDRFFile, col_name: str) -> bool:
    """True when this column's values carry an ``AC=`` accession.

    Dispatching on the value rather than the column name matters because
    ontology-controlled columns are written in BOTH styles across the corpus:
    ``characteristics[...]`` conventionally hold a bare label, while
    ``comment[...]`` CV columns hold ``NT=<label>;AC=<accession>``. Handing a
    structured value to the bare-label checker makes it search OLS for the
    literal string ``"NT=label free sample;AC=MS:1002038"``, which can never
    match, and the term is then reported as hallucinated.

    Only the first non-reserved value is inspected: a column mixes styles
    only if it is already malformed, and that is reported elsewhere.
    """
    for row in sdrf.rows:
        val = row.get(col_name, "").strip()
        if val and val.lower() not in ("not available", "not applicable"):
            return "AC=" in val
    return False


def _check_modification_column(
    sdrf: SDRFFile,
    col_name: str,
    report: HallucinationReport,
    ols_client: OLSClient | None = None,
    verify_online: bool = False,
    unimod: UnimodObo | None = None,
) -> None:
    """Check all modification parameter values in a column.

    The offline pass catches the well-known swapped pairs and can name the
    correct accession. It can only speak about the ~20 accessions in
    UNIMOD_KNOWN, so anything outside that map used to pass unexamined --
    which is how accessions naming a completely different chemistry survive
    (`NT=Carbamidomethyl;AC=UNIMOD:1067`, where UNIMOD:1067 is `Asp->Cys`).
    The online pass resolves the accession and compares it to the stated name.
    """
    # Group by unique value to avoid redundant checks
    value_rows: dict[str, list[int]] = {}
    for i, row in enumerate(sdrf.rows):
        val = row.get(col_name, "").strip()
        if val and val.lower() not in ("not available", "not applicable"):
            value_rows.setdefault(val, []).append(i + 1)  # 1-indexed

    for value, rows in value_rows.items():
        report.total_terms_checked += 1
        verified, swaps, warnings = _check_modification_cell(value, col_name, rows)
        report.verified.extend(verified)
        report.unimod_swaps.extend(swaps)

        if swaps or not verify_online or not ols_client:
            continue

        mod = parse_modification(value)
        if not mod.ac or any(v.accession == mod.ac for v in verified):
            continue

        try:
            term = ols_client.resolve_accession(mod.ac)
        except requests.RequestException as exc:
            report.unverified.append(NotedTerm(
                column=col_name, label=value, rows=rows,
                reason=f"OLS error ({type(exc).__name__}); not verified"))
            continue
        if term is None and unimod is not None and mod.ac.upper().startswith("UNIMOD:"):
            # OLS loads an older UNIMOD release; ask UNIMOD itself before calling
            # a recent accession (UNIMOD:2114 Lactylation) invented.
            try:
                name = unimod.name(mod.ac)
            except (requests.RequestException, OSError) as exc:
                report.unverified.append(NotedTerm(
                    column=col_name, label=value, rows=rows,
                    reason=(f"{mod.ac} not in OLS and UNIMOD unreachable "
                            f"({type(exc).__name__}); not verified")))
                continue
            if name is not None:
                term = OLSTerm(iri="", label=name, short_form=mod.ac,
                               ontology_name="unimod")
        if term is None:
            report.hallucinated.append(HallucinatedTerm(
                column=col_name, accession=mod.ac, label=mod.nt, rows=rows,
                message=f"Accession {mod.ac} not found in UNIMOD"))
        elif _modification_label_matches(mod.nt, term.label, mod.ac):
            report.verified.append(VerifiedTerm(
                column=col_name, accession=mod.ac, label=mod.nt,
                ontology=term.ontology_name or "UNIMOD"))
        else:
            report.mismatched.append(MismatchedTerm(
                column=col_name, accession=mod.ac, expected_label=mod.nt,
                actual_label=term.label, rows=rows,
                message=(f"{mod.ac} is '{term.label}', not '{mod.nt}'")))


# Accessions that legitimately carry several product names. UNIMOD gives the
# TMT plexes one term because they are the same chemistry at nominal mass.
_MULTINAME_ACCESSIONS: dict[str, set[str]] = {
    "UNIMOD:737": {"tmt", "tmt2plex", "tmt6plex", "tmt10plex", "tmt11plex"},
    "UNIMOD:2016": {"tmtpro", "tmtpro16plex", "tmtpro18plex"},
    "UNIMOD:214": {"itraq", "itraq4plex"},
    "UNIMOD:730": {"itraq", "itraq8plex"},
}

# Endings that turn a residue name into a process name ("Deamidated" ->
# "Deamidation", "Phospho" -> "Phosphorylation"). Ordered longest-first.
_NAME_SUFFIXES = ("rylation", "ylation", "ation", "ated", "ion", "ed")

# A plex count is a product variant, not a different chemistry: TMT -> TMT6plex.
_PLEX_SUFFIX = re.compile(r"^\d*plex$")


def _normalise_mod_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _stem_mod_name(name: str) -> str:
    for suffix in _NAME_SUFFIXES:
        if name.endswith(suffix) and len(name) - len(suffix) >= 4:
            return name[: -len(suffix)]
    return name


def _modification_label_matches(nt: str, label: str, accession: str) -> bool:
    """Does `nt` name the same modification as UNIMOD's `label`?

    Tuned against every NT/AC pair in bigbio/sdrf-annotated-datasets: accepts
    99.2% of rows, and every rejected pair inspected named a genuinely
    different chemistry.

    The rules are deliberately narrow rather than "is one a substring of the
    other". Substring matching looks appealing (`TMT` in `TMT6plex`) but
    silently accepts real swaps -- `Trimethyl` contains `Methyl`,
    `Carbamidomethyl` contains `Methyl`, `Pyridylacetyl` contains `Acetyl` --
    and those are exactly the errors this check exists to find. A false
    positive here is also not free: it pushes a curator, or an agent, to
    "correct" an annotation that was right.
    """
    a, b = _normalise_mod_name(nt), _normalise_mod_name(label)
    if not a or not b:
        return True                                  # nothing to contradict
    if a == b:
        return True

    # a plex count or a grammatical ending appended to the shorter name
    lo, hi = (a, b) if len(a) < len(b) else (b, a)
    if hi.startswith(lo):
        rest = hi[len(lo):]
        if _PLEX_SUFFIX.match(rest) or rest in _NAME_SUFFIXES:
            return True                              # TMT/TMT6plex, Phospho/Phosphorylation

    if _stem_mod_name(a) == _stem_mod_name(b):
        return True                                  # Deamidation/Deamidated

    # UNIMOD prefixes isotope labels with "Label:"; the corpus often omits it
    if b.startswith("label") and b[len("label"):] == a:
        return True                                  # 13C6-15N4 / Label:13C(6)15N(4)

    return a in _MULTINAME_ACCESSIONS.get(accession, frozenset())


def _check_structured_column(
    sdrf: SDRFFile,
    col_name: str,
    inner_name: str,
    expected_onts: list[str],
    report: HallucinationReport,
    ols_client: OLSClient | None,
    verify_online: bool,
) -> None:
    """Check instrument or cleavage agent columns (AC=;NT= format)."""
    from tools.sdrf_parser import parse_instrument

    value_rows: dict[str, list[int]] = {}
    for i, row in enumerate(sdrf.rows):
        val = row.get(col_name, "").strip()
        if val and val.lower() not in ("not available", "not applicable"):
            value_rows.setdefault(val, []).append(i + 1)

    for value, rows in value_rows.items():
        inst = parse_instrument(value)
        if not inst.ac:
            continue

        report.total_terms_checked += 1

        if not verify_online or not ols_client:
            continue

        try:
            result = ols_client.verify_accession(inst.ac, inst.nt)
        except requests.RequestException as exc:
            report.unverified.append(NotedTerm(
                column=col_name, label=value, rows=rows,
                reason=f"OLS error ({type(exc).__name__}); not verified"))
            continue
        if not result.exists:
            report.hallucinated.append(HallucinatedTerm(
                column=col_name,
                accession=inst.ac,
                label=inst.nt,
                rows=rows,
                message=result.message,
            ))
        elif not result.label_match:
            report.mismatched.append(MismatchedTerm(
                column=col_name,
                accession=inst.ac,
                expected_label=inst.nt,
                actual_label=result.resolved_term.label if result.resolved_term else "",
                rows=rows,
                message=result.message,
            ))
        else:
            report.verified.append(VerifiedTerm(
                column=col_name,
                accession=inst.ac,
                label=inst.nt,
                ontology=result.resolved_term.ontology_name if result.resolved_term else "",
            ))

        # Check ontology source
        if expected_onts and result.exists and result.resolved_term:
            prefix = inst.ac.split(":")[0].upper()
            if prefix not in [o.upper() for o in expected_onts]:
                report.wrong_ontology.append(WrongOntologyTerm(
                    column=col_name,
                    accession=inst.ac,
                    label=inst.nt,
                    expected_ontologies=expected_onts,
                    actual_ontology=prefix,
                    rows=rows,
                ))


def _label_matches(value: str, term, cell_line: bool) -> bool:
    """CLO and BTO name a cell line '<name> cell' ('NALM-6 cell', 'U-251MG cell'), so the
    Cellosaurus name the SDRF carries is only ever a match once that suffix is allowed."""
    if _labels_match(value, term.label, term.synonyms):
        return True
    return cell_line and _labels_match(f"{value} cell", term.label, term.synonyms)


def _find_in_ols(
    value: str,
    rows: list[int],
    col_name: str,
    expected_onts: list[str],
    report: HallucinationReport,
    ols_client: OLSClient,
    cell_line: bool,
) -> bool:
    """Look ``value`` up in OLS and record it as verified or wrong-ontology; True if found.

    Raises ``requests.RequestException`` when OLS cannot be reached, which the caller reports as
    unverified rather than hallucinated.
    """
    # Search in expected ontologies — use exact search for precision
    found = False
    for ont in expected_onts:
        terms = ols_client.search_term(value, ontology_id=ont, exact=True, rows=10)
        for term in terms:
            if _label_matches(value, term, cell_line):
                report.verified.append(VerifiedTerm(
                    column=col_name,
                    accession=term.short_form,
                    label=value,
                    ontology=ont,
                ))
                found = True
                break
        if found:
            break

    if not found:
        # Try broad exact search across all ontologies
        terms = ols_client.search_term(value, exact=True, rows=10)
        for term in terms:
            if _label_matches(value, term, cell_line):
                prefix = term.short_form.split(":")[0].upper() if ":" in term.short_form else ""
                if prefix and prefix not in [o.upper() for o in expected_onts]:
                    report.wrong_ontology.append(WrongOntologyTerm(
                        column=col_name,
                        accession=term.short_form,
                        label=value,
                        expected_ontologies=expected_onts,
                        actual_ontology=prefix,
                        rows=rows,
                    ))
                else:
                    report.verified.append(VerifiedTerm(
                        column=col_name,
                        accession=term.short_form,
                        label=value,
                        ontology=term.ontology_name,
                    ))
                found = True
                break

    if not found:
        # Final fallback: fuzzy search to avoid false positives on terms
        # that exist in OLS but aren't caught by exact matching
        terms = ols_client.search_term(value, rows=10)
        for term in terms:
            if _label_matches(value, term, cell_line):
                prefix = term.short_form.split(":")[0].upper() if ":" in term.short_form else ""
                if prefix and prefix not in [o.upper() for o in expected_onts]:
                    report.wrong_ontology.append(WrongOntologyTerm(
                        column=col_name,
                        accession=term.short_form,
                        label=value,
                        expected_ontologies=expected_onts,
                        actual_ontology=prefix,
                        rows=rows,
                    ))
                else:
                    report.verified.append(VerifiedTerm(
                        column=col_name,
                        accession=term.short_form,
                        label=value,
                        ontology=term.ontology_name,
                    ))
                found = True
                break
    return found


_CELLOSAURUS_ACCESSION = "cellosaurus accession"


def _row_cellosaurus_accessions(sdrf: SDRFFile) -> dict[int, str]:
    """1-based row -> the CVCL_ accession in that row's characteristics[cellosaurus accession]."""
    keys = [sdrf.key_for_column(i) for i, c in enumerate(sdrf.columns)
            if c.inner_name.lower() == _CELLOSAURUS_ACCESSION]
    out: dict[int, str] = {}
    for n, row in enumerate(sdrf.rows, start=1):
        for k in keys:
            m = re.search(r"CVCL_[A-Z0-9]{4}", row.get(k, ""), re.IGNORECASE)
            if m:
                out[n] = m.group(0).upper()
                break
    return out


def _cellosaurus_names_match(value: str, accessions: list[str],
                             client: CellosaurusClient | None) -> list[str] | None:
    """The accessions whose Cellosaurus name or synonym is ``value``.

    None when nothing matched and at least one accession could not be looked up, so the
    caller reports the value as unverified rather than hallucinated.
    """
    if client is None:
        return None
    matched, failed = [], False
    for acc in accessions:
        names = client.names(acc)
        if names is None:
            failed = True
        elif any(_labels_match(value, n, []) for n in names):
            matched.append(acc)
    if not matched and failed:
        return None
    return matched


def _check_ontology_column(
    sdrf: SDRFFile,
    col_name: str,
    inner_name: str,
    expected_onts: list[str],
    report: HallucinationReport,
    ols_client: OLSClient | None,
    verify_online: bool,
    cellosaurus_client: CellosaurusClient | None = None,
) -> None:
    """Check a standard ontology-controlled column (label-only values).

    These columns contain just labels (e.g. "Homo sapiens", "breast carcinoma"),
    not accession-structured values. We verify the label resolves to a real
    term in the expected ontology.
    """
    cell_line = inner_name.lower() == "cell line"
    value_rows: dict[str, list[int]] = {}
    for i, row in enumerate(sdrf.rows):
        val = row.get(col_name, "").strip()
        if val and val.lower() not in ("not available", "not applicable", "normal"):
            value_rows.setdefault(val, []).append(i + 1)

    if not verify_online or not ols_client:
        return
    accessions = _row_cellosaurus_accessions(sdrf) if cell_line else {}

    for value, rows in value_rows.items():
        report.total_terms_checked += 1
        try:
            found = _find_in_ols(value, rows, col_name, expected_onts, report, ols_client,
                                 cell_line)
        except requests.RequestException as exc:
            report.unverified.append(NotedTerm(
                column=col_name, label=value, rows=rows,
                reason=f"OLS error ({type(exc).__name__}); not verified"))
            continue

        if not found and cell_line:
            # Many cell lines have no CLO/BTO/EFO term at all. A value that is the Cellosaurus
            # name or a synonym of the row's own accession is real, not hallucinated (#113).
            accs = sorted({accessions[r] for r in rows if accessions.get(r)})
            if accs:
                outcome = _cellosaurus_names_match(value, accs, cellosaurus_client)
                if outcome is None:
                    report.unverified.append(NotedTerm(
                        column=col_name, label=value, rows=rows,
                        reason=f"no ontology term; Cellosaurus could not be reached for "
                               f"{', '.join(accs)}"))
                    continue
                if outcome:
                    report.cellosaurus_only.append(NotedTerm(
                        column=col_name, label=value, rows=rows,
                        reason=f"no ontology term (Cellosaurus name or synonym of "
                               f"{', '.join(outcome)})"))
                    continue

        # If still not found after all search strategies, it may be hallucinated
        if not found:
            report.hallucinated.append(HallucinatedTerm(
                column=col_name,
                accession="(label-only)",
                label=value,
                rows=rows,
                message=f"Label '{value}' not found in {', '.join(expected_onts)}",
            ))


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description="Detect ontology hallucinations in SDRF files"
    )
    parser.add_argument("sdrf_file", help="Path to .sdrf.tsv file")
    parser.add_argument(
        "--offline", action="store_true",
        help="Skip OLS API calls (only check UNIMOD swaps offline)"
    )
    parser.add_argument(
        "--spec", default=None,
        help="Path to TERMS.tsv (default: the spec bundled with sdrf-skills)"
    )
    args = parser.parse_args(argv)

    report = detect_hallucinations(
        args.sdrf_file,
        verify_online=not args.offline,
        spec_path=args.spec,
    )
    print(report.summary())

    if report.unimod_swaps:
        print("\nUNIMOD Swaps Detected:")
        for swap in report.unimod_swaps:
            print(f"  Row(s) {swap.rows}: {swap.column}")
            print(f"    Wrong:   {swap.wrong_accession} labeled '{swap.wrong_name_for_accession}'")
            print(f"    Correct: {swap.correct_accession} = '{swap.correct_name}'")

    if report.hallucinated:
        print("\nHallucinated Terms:")
        for h in report.hallucinated:
            print(f"  Row(s) {h.rows}: {h.column}")
            print(f"    '{h.label}' ({h.accession}) — {h.message}")

    if report.mismatched:
        print("\nLabel Mismatches:")
        for m in report.mismatched:
            print(f"  Row(s) {m.rows}: {m.column}")
            print(f"    Expected: '{m.expected_label}', OLS says: '{m.actual_label}'")

    for title, notes in (("Cellosaurus only (no ontology term)", report.cellosaurus_only),
                         ("Unverified", report.unverified)):
        if notes:
            print(f"\n{title}:")
            for n in notes:
                print(f"  Row(s) {n.rows}: '{n.label}' in {n.column} - {n.reason}")

    if not report.is_clean:
        sys.exit(1)


if __name__ == "__main__":
    main()
