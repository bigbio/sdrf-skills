"""Detect and audit an SDRF annotation that already exists for a dataset.

Annotating a dataset that is already annotated is not a no-op: the existing file
may be complete and correct (in which case re-annotating wastes effort and
produces a noisy diff), or it may be silently wrong (in which case shipping a
"new" annotation alongside it hides the defect). This module answers both
questions mechanically so the skill can stop and ask the user with evidence
rather than guessing.

The audit deliberately only reports defects that can be established from the
deposit itself — run coverage, organism agreement, structural misuse of the
replicate/fraction columns, malformed CV terms. It never judges biological
interpretation, which needs a human.

Typical use, once the skill has established that an annotation exists and has
fetched its text:

    report = audit(existing_sdrf_text, deposited_runs, pride_organisms, accession)
    print(report.render())
    # report.recommendation is a SUGGESTION - the user still chooses.
"""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse
import urllib.request
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from tools.line_endings import fold_line_endings

# Severity drives the recommendation, not the wording of the message.
BLOCKER = "blocker"   # the annotation misrepresents the deposit
MAJOR = "major"       # real defect, but the file still describes the right data
MINOR = "minor"       # convention drift

SPIKED_COMPOUND = "characteristics[spiked compound]"
SPIKED_NT_KEY_RE = re.compile(r"(?:^|;)\s*NT\s*=", re.I)


@dataclass
class Finding:
    code: str
    severity: str
    summary: str
    evidence: str = ""

    def __str__(self) -> str:
        tail = f"  [{self.evidence}]" if self.evidence else ""
        return f"{self.severity.upper():8s} {self.code}: {self.summary}{tail}"


@dataclass
class AuditReport:
    accession: str
    n_rows: int = 0
    findings: list[Finding] = field(default_factory=list)
    # Run counts against the deposit; None when no deposited runs were supplied.
    coverage: dict | None = None

    @property
    def blockers(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == BLOCKER]

    @property
    def clean(self) -> bool:
        return not self.findings

    @property
    def recommendation(self) -> str:
        """What to suggest to the user. The user still decides."""
        if self.clean:
            return "leave"
        if self.blockers:
            return "reannotate"
        return "fix"

    def to_dict(self) -> dict:
        return {
            "accession": self.accession,
            "rows": self.n_rows,
            "recommendation": self.recommendation,
            "coverage": self.coverage,
            "findings": [vars(f) for f in self.findings],
        }

    def render(self) -> str:
        if self.clean:
            return (
                f"{self.accession} is already annotated ({self.n_rows} rows) and the "
                f"automated audit found no defects."
            )
        headline = (f"{self.accession} is already annotated ({self.n_rows} rows), "
                    f"but the audit found {len(self.findings)} issue(s):")
        lines = [headline, ""]
        order = {BLOCKER: 0, MAJOR: 1, MINOR: 2}
        lines += [f"  {f}" for f in sorted(self.findings, key=lambda f: order[f.severity])]
        return "\n".join(lines)


def _read(sdrf_text: str) -> tuple[list[str], list[list[str]]]:
    # An SDRF saved from Excel commonly carries a UTF-8 BOM. Left in place it
    # turns the first header cell into "﻿source name", every column lookup
    # misses, and the audit reports a clean file — the worst possible failure
    # mode for a gate.
    sdrf_text = sdrf_text.lstrip("﻿")
    # A lone CR ends a line like LF and CRLF (an SDRF saved with classic Mac line endings);
    # left in place the csv reader refuses the whole file.
    rows = list(csv.reader(io.StringIO(fold_line_endings(sdrf_text)), delimiter="\t"))
    if not rows:
        return [], []
    return rows[0], [r for r in rows[1:] if r]


def _cols(header: Sequence[str], name: str) -> list[int]:
    """All indices for a column name — SDRF legitimately repeats some columns."""
    return [i for i, c in enumerate(header) if c.strip() == name]


def _values(rows: Iterable[Sequence[str]], idx: Sequence[int]) -> set[str]:
    return {r[i] for r in rows for i in idx if i < len(r)}


# Archive wrappers a repository may add around a run. Bruker `.d` is a
# DIRECTORY, so PRIDE can only ship it zipped; the SDRF names the `.d` itself.
_ARCHIVE_SUFFIXES = (".tar.gz", ".tar.bz2", ".tar", ".zip", ".7z", ".gz")


def _strip_archive_suffix(name: str) -> str:
    for suffix in _ARCHIVE_SUFFIXES:
        if name.lower().endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    return name


def _same_modulo_archive_suffix(deposited: set[str], annotated: set[str]) -> bool:
    """True when the two run sets differ only by an archive wrapper.

    Requires both sides to stay the same size after stripping, so that two
    genuinely different runs collapsing onto one name is not mistaken for a
    tidy suffix mismatch.
    """
    if not deposited or not annotated:
        return False
    dep = {_strip_archive_suffix(n) for n in deposited}
    ann = {_strip_archive_suffix(n) for n in annotated}
    if len(dep) != len(deposited) or len(ann) != len(annotated):
        return False
    return dep == ann


def audit(
    sdrf_text: str,
    deposited_runs: Iterable[str] | None = None,
    pride_organisms: Iterable[str] | None = None,
    accession: str = "",
) -> AuditReport:
    """Audit an existing SDRF against what the deposit actually contains.

    `deposited_runs` and `pride_organisms` are optional: when they are not
    supplied the corresponding checks are skipped rather than guessed at.
    """
    header, rows = _read(sdrf_text)
    report = AuditReport(accession=accession, n_rows=len(rows))
    if not header:
        report.findings.append(Finding("empty", BLOCKER, "the existing SDRF is empty"))
        return report

    # ---- run coverage -----------------------------------------------------
    file_ix = _cols(header, "comment[data file]")
    if deposited_runs is not None and not file_ix:
        # Evidence WAS supplied, so this is not a skipped check - the SDRF
        # cannot support it. Staying silent here would return "leave" for a
        # file that has no run mapping at all.
        report.findings.append(Finding(
            "no_data_file_column", BLOCKER,
            "the SDRF has no comment[data file] column, so no row can be tied "
            "to a deposited run"))
    if deposited_runs is not None and file_ix:
        deposited = {r.strip() for r in deposited_runs if r.strip()}
        raw = _values(rows, file_ix)
        annotated = {v.strip() for v in raw if v.strip()}
        # A blank cell is a real defect, but calling it an "invented run" is
        # confusing, so it is reported on its own.
        if any(not v.strip() for v in raw):
            report.findings.append(Finding(
                "blank_data_file", MAJOR,
                "comment[data file] has blank cell(s), so some rows name no run"))
        missing = deposited - annotated
        invented = annotated - deposited

        # A systematic archive-suffix mismatch is not a wrong annotation, but
        # it presents as one: PRIDE ships Bruker `.d` directories zipped, so a
        # deposited-run list taken straight from the file listing holds
        # `<run>.d.zip` while the SDRF (correctly) names `<run>.d`. Every run
        # then lands in BOTH sets and the audit emits 2N blockers reading
        # "the annotation does not match the deposit" -- which invites a
        # caller to "repair" a correct SDRF into a broken one. Detect the
        # systematic case and report it once, naming the real fix.
        if missing and invented and _same_modulo_archive_suffix(deposited, annotated):
            report.findings.append(Finding(
                "run_name_suffix_mismatch", MAJOR,
                (f"the {len(deposited)} deposited run(s) and the annotated runs are "
                 "identical apart from an archive suffix, so neither set is wrong "
                 "about which runs exist"),
                ("normalise one side: comment[data file] names the unpacked run "
                 f"(e.g. {sorted(annotated)[0]}), not the archive PRIDE ships "
                 f"(e.g. {sorted(deposited)[0]})")))
            missing = invented = set()

        dep_names = {_strip_archive_suffix(n) for n in deposited}
        matched = dep_names & {_strip_archive_suffix(n) for n in annotated}
        report.coverage = {
            "deposited_runs": len(deposited),
            "annotated_runs": len(annotated),
            "matched_runs": len(matched),
            "fraction": round(len(matched) / len(dep_names), 4) if dep_names else None,
            "missing": sorted(missing),
            "invented": sorted(invented),
        }

        if missing:
            report.findings.append(Finding(
                "missing_runs", BLOCKER,
                f"{len(missing)} deposited run(s) are not annotated",
                ", ".join(sorted(missing)[:3]) + ("..." if len(missing) > 3 else "")))
        if invented:
            report.findings.append(Finding(
                "invented_runs", BLOCKER,
                f"{len(invented)} annotated run(s) do not exist in the deposit",
                ", ".join(sorted(invented)[:3]) + ("..." if len(invented) > 3 else "")))

    # ---- organism agreement ----------------------------------------------
    org_ix = _cols(header, "characteristics[organism]")
    if pride_organisms and not org_ix:
        report.findings.append(Finding(
            "no_organism_column", BLOCKER,
            "the SDRF has no characteristics[organism] column, so the organisms "
            "PRIDE registers cannot be checked"))
    if pride_organisms and org_ix:
        def norm(s: str) -> str:
            s = re.sub(r"NT=([^;]*).*", r"\1", s)
            s = re.sub(r"\(.*?\)", "", s)
            return re.sub(r"\s+", " ", s).strip().lower()

        declared = {norm(o) for o in pride_organisms} - {""}
        used = {norm(v) for v in _values(rows, org_ix)} - {"", "not available", "not applicable"}
        unrepresented = {d for d in declared if not any(d in u or u in d for u in used)}
        if unrepresented:
            report.findings.append(Finding(
                "organism_mismatch", BLOCKER,
                (f"PRIDE registers {len(declared)} organism(s) but "
                 f"{len(unrepresented)} never appear in the SDRF"),
                "missing: " + ", ".join(sorted(unrepresented))))

    # ---- replicate / fraction columns used as row counters ----------------
    for col in ("comment[technical replicate]", "comment[fraction identifier]",
                "characteristics[biological replicate]"):
        ix = _cols(header, col)
        if not ix or len(rows) < 3:
            continue
        vals = [r[ix[0]] for r in rows if ix[0] < len(r)]
        if len(set(vals)) == len(vals) and set(vals) == {str(i) for i in range(1, len(vals) + 1)}:
            report.findings.append(Finding(
                "counter_abuse", MAJOR,
                f"{col} runs 1..{len(vals)} with every row distinct — it is being used "
                f"as a row index, not a replicate/fraction number"))

    # ---- malformed CV terms ----------------------------------------------
    # Provenance columns legitimately use NT=<name>;VV=<version> and carry no
    # ontology accession. They are excluded BY NAME: exempting every value that
    # merely contains "VV=" would also excuse a real CV column written that way,
    # and an empty "AC=" is not an accession either.
    provenance = {"comment[sdrf template]", "comment[sdrf annotation tool]"}
    has_accession = re.compile(r"AC=\s*\S")
    malformed = set()
    for i, col in enumerate(header):
        if not col.startswith("comment[") or col in provenance:
            continue
        for r in rows:
            if i >= len(r):
                continue
            v = r[i]
            if v.startswith("NT=") and not has_accession.search(v):
                malformed.add(f"{col}={v}")
    if malformed:
        report.findings.append(Finding(
            "cv_term_no_accession", MAJOR,
            f"{len(malformed)} CV term(s) carry NT= with no AC= accession",
            "; ".join(sorted(malformed)[:2])))

    # ---- factor value ------------------------------------------------------
    if not any(c.startswith("factor value[") for c in header):
        report.findings.append(Finding(
            "no_factor_value", MAJOR,
            "the SDRF declares no factor value column"))

    # ---- convention drift --------------------------------------------------
    char_ntac = sorted({
        c for i, c in enumerate(header)
        if c.startswith("characteristics[") and c.strip().lower() != SPIKED_COMPOUND
        for r in rows if i < len(r) and ("NT=" in r[i] or "AC=" in r[i])
    })
    if char_ntac:
        report.findings.append(Finding(
            "characteristics_not_bare_label", MINOR,
            f"{len(char_ntac)} characteristics column(s) use NT=..;AC=.. instead of a bare label",
            ", ".join(char_ntac[:3])))
    # spiked compound has its own AC= key (a spiked protein's UniProt accession) but no NT= key
    if any(c.strip().lower() == SPIKED_COMPOUND and i < len(r) and SPIKED_NT_KEY_RE.search(r[i])
           for i, c in enumerate(header) for r in rows):
        report.findings.append(Finding(
            "characteristics_not_bare_label", MINOR,
            "characteristics[spiked compound] has an NT= key; the compound name is CN=",
            SPIKED_COMPOUND))

    if accession:
        src_ix = _cols(header, "source name")
        if src_ix:
            srcs = _values(rows, src_ix)
            expected = re.compile(rf"{re.escape(accession)}-Sample-\d+")
            if srcs and not all(expected.fullmatch(s.strip()) for s in srcs):
                report.findings.append(Finding(
                    "source_name_convention", MINOR,
                    "source name does not follow <ACCESSION>-Sample-<n>",
                    min(srcs)))

    return report


# ---------------------------------------------------------------------------
# Lookup in the community repository
# ---------------------------------------------------------------------------

CURATED_REPO = "bigbio/sdrf-annotated-datasets"
_TREE_URL = f"https://api.github.com/repos/{CURATED_REPO}/git/trees/HEAD?recursive=1"
_RAW_URL = f"https://raw.githubusercontent.com/{CURATED_REPO}/HEAD/"

# Columns that name runs rather than describe samples or methods.
_NOT_SUMMARISED = {"comment[data file]", "comment[file uri]"}
_SUMMARY_CAP = 20


def _http_get(url: str) -> bytes:
    """GET a URL. Raises on any HTTP or network error."""
    req = urllib.request.Request(url, headers={"User-Agent": "sdrf-skills"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def curated_files(accessions: Iterable[str]) -> dict[str, list[str]]:
    """Map each accession to its SDRF paths in the community repository.

    One listing of the whole repository covers every accession. An accession owns
    every SDRF in its directory (suffixed variants such as `-tmt`, `-celllines`)
    plus the few files stored flat in `datasets/`. Raises on any failure, so a
    failed lookup is never mistaken for "not curated".
    """
    tree = json.loads(_http_get(_TREE_URL))
    # ponytail: one recursive listing; GitHub truncates past 100k entries (24,550
    # in 2026-10). If it ever does, list datasets/<ACC> per accession instead.
    if tree.get("truncated"):
        raise RuntimeError(f"GitHub truncated the {CURATED_REPO} listing")
    found: dict[str, list[str]] = {a.strip().upper(): [] for a in accessions}
    for item in tree.get("tree", []):
        parts = item.get("path", "").split("/")
        if parts[0] != "datasets" or not parts[-1].endswith(".sdrf.tsv"):
            continue
        owner = parts[-2] if parts[-2] != "datasets" else parts[-1].split(".")[0].split("-")[0]
        if owner in found:
            found[owner].append(item["path"])
    return found


def fetch_curated(path: str) -> str:
    """Download one curated SDRF. Raises unless the body is an SDRF table."""
    text = _http_get(_RAW_URL + urllib.parse.quote(path)).decode("utf-8", errors="replace")
    header, _ = _read(text)
    if not header or header[0].strip().lower() != "source name":
        raise ValueError(f"{path}: download is not an SDRF (empty, or an error page)")
    return text


def summarize(sdrf_text: str) -> dict:
    """Row count plus the distinct values of every characteristics / comment /
    factor value column: what a screen checks its criteria against, in a few
    lines per file instead of every row."""
    header, rows = _read(sdrf_text)
    columns: dict[str, list[str]] = {}
    for name in dict.fromkeys(h.strip() for h in header):
        low = name.lower()
        if low in _NOT_SUMMARISED or not low.startswith(
                ("characteristics[", "comment[", "factor value[")):
            continue
        values = sorted(_values(rows, _cols(header, name)))
        extra = len(values) - _SUMMARY_CAP
        columns[name] = values[:_SUMMARY_CAP] + ([f"... {extra} more"] if extra > 0 else [])
    return {"rows": len(rows), "columns": columns}
