"""Corpus / campaign triage for SDRF annotations.

Answers the operational question: for each accession in a campaign list (or a
BigBio checkout), what exists where, and what should happen next?

This is inventory + cheap structural triage by default. Local SDRFs are also
checked against the review gate (read-only): a local file is ``promote`` only
when its hash-bound receipt is a current PASS; otherwise its action is ``review``. Optional ``--deep``
runs existing per-file tools (structure / score / check) on SDRF paths that
exist. It does not re-annotate and does not judge biology beyond deposit-local
heuristics already used elsewhere in sdrf-tools.

Typical Nordic pilot::

    sdrf-tools audit-corpus \\
      --root /path/to/sdrf-annotated-datasets \\
      --accessions /path/to/NordicSDRF/deep/nordic/nordic_pilot_accessions.txt \\
      --local-annotations /path/to/NordicSDRF/annotations \\
      --json -o /path/to/NordicSDRF/deep/nordic/nordic_corpus_audit.json
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

ACCESSION_RE = re.compile(r"^(?:PXD|PAD|MSV|IPX)\d+$", re.I)
PXD_RE = re.compile(r"PXD\d{6}")

# Location / presence classes
CLS_DATASETS = "datasets"
CLS_SANDBOX_DRAFT = "sandbox_draft"          # has .sdrf.tsv, no BLOCKED.md
CLS_SANDBOX_BLOCKED = "sandbox_blocked"      # BLOCKED.md only (or + empty)
CLS_SANDBOX_BOTH = "sandbox_both"            # BLOCKED.md and .sdrf.tsv
CLS_SANDBOX_EMPTY = "sandbox_empty"          # folder, neither
CLS_LOCAL_SDRF = "local_sdrf"
CLS_LOCAL_BLOCKED = "local_blocked"
CLS_MISSING = "missing"                      # not in corpus, no local artifact

# Recommended actions (showcase vocabulary)
ACT_KEEP = "keep"
ACT_PROMOTE = "promote"              # sandbox draft looks viable → datasets
ACT_FIX = "fix"                      # SDRF exists but cheap checks fail
ACT_DELETE_SANDBOX = "delete_sandbox"  # blocked-only / empty / superseded
ACT_REANNOTATE = "reannotate"
ACT_INSPECT = "inspect"              # needs human / deep pass
ACT_ANNOTATE = "annotate"            # listed, nothing useful yet
ACT_REVIEW = "review"                # local SDRF lacks a current passing review receipt

# Review-gate findings on local SDRFs (see tools/review_gate.py)
REVIEW_APPROVED = "review_approved"
REVIEW_MISSING = "review_missing"
REVIEW_STALE = "review_stale"
REVIEW_FAILED = "review_failed"
REVIEW_UNKNOWN = "review_state_unavailable"
REVIEW_BLOCKING = frozenset({REVIEW_MISSING, REVIEW_STALE, REVIEW_FAILED})


@dataclass
class Finding:
    code: str
    severity: str  # blocker | major | minor | info
    summary: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AccessionAudit:
    accession: str
    in_datasets: bool = False
    in_sandbox: bool = False
    sandbox_kind: str | None = None  # draft|blocked|both|empty
    local_sdrf: bool = False
    local_blocked: bool = False
    dataset_files: list[str] = field(default_factory=list)
    sandbox_files: list[str] = field(default_factory=list)
    local_files: list[str] = field(default_factory=list)
    classes: list[str] = field(default_factory=list)
    action: str = ACT_INSPECT
    findings: list[Finding] = field(default_factory=list)
    deep: dict | None = None

    @property
    def severity(self) -> str:
        order = {"blocker": 0, "major": 1, "minor": 2, "info": 3}
        if not self.findings:
            return "info"
        return min(self.findings, key=lambda f: order.get(f.severity, 9)).severity

    def to_dict(self) -> dict:
        d = asdict(self)
        d["severity"] = self.severity
        return d


@dataclass
class CorpusReport:
    root: str
    n_accessions: int
    counts: dict[str, int] = field(default_factory=dict)
    action_counts: dict[str, int] = field(default_factory=dict)
    records: list[AccessionAudit] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "n_accessions": self.n_accessions,
            "counts": self.counts,
            "action_counts": self.action_counts,
            "records": [r.to_dict() for r in self.records],
        }

    def render_text(self, *, max_rows: int = 50) -> str:
        lines = [
            f"Corpus audit — {self.n_accessions} accessions",
            f"Root: {self.root}",
            "",
            "Presence:",
        ]
        for k, v in sorted(self.counts.items()):
            lines.append(f"  {k:24s} {v:5d}")
        lines.append("")
        lines.append("Actions:")
        for k, v in sorted(self.action_counts.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"  {k:24s} {v:5d}")

        # Priority table: blockers/majors first
        interesting = [
            r for r in self.records
            if r.action not in (ACT_KEEP,) or r.severity in ("blocker", "major")
        ]
        interesting.sort(key=lambda r: (
            {"blocker": 0, "major": 1, "minor": 2, "info": 3}.get(r.severity, 9),
            r.action,
            r.accession,
        ))
        lines.append("")
        lines.append(f"Priority rows (showing up to {max_rows} of {len(interesting)}):")
        lines.append(
            f"{'ACCESSION':12s} {'ACTION':16s} {'SEV':8s} CLASSES / FINDINGS"
        )
        for r in interesting[:max_rows]:
            finding = r.findings[0].summary if r.findings else ""
            classes = ",".join(r.classes)
            lines.append(
                f"{r.accession:12s} {r.action:16s} {r.severity:8s} {classes}  {finding}"
            )
        if len(interesting) > max_rows:
            lines.append(f"  … {len(interesting) - max_rows} more")
        return "\n".join(lines) + "\n"

    def render_tsv(self) -> str:
        buf = [
            "accession\tin_datasets\tin_sandbox\tsandbox_kind\tlocal_sdrf\t"
            "local_blocked\taction\tseverity\tclasses\tfindings"
        ]
        for r in self.records:
            findings = " | ".join(f"{f.severity}:{f.code}:{f.summary}" for f in r.findings)
            buf.append(
                "\t".join([
                    r.accession,
                    str(r.in_datasets).lower(),
                    str(r.in_sandbox).lower(),
                    r.sandbox_kind or "",
                    str(r.local_sdrf).lower(),
                    str(r.local_blocked).lower(),
                    r.action,
                    r.severity,
                    ",".join(r.classes),
                    findings.replace("\t", " "),
                ])
            )
        return "\n".join(buf) + "\n"


def load_accessions(path: Path) -> list[str]:
    """Load accessions from a text file (one per line) or extract PXD ids from free text."""
    text = path.read_text(errors="replace")
    found: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        tok = line.strip().split()[0] if line.strip() else ""
        if ACCESSION_RE.match(tok):
            key = tok.upper() if tok.upper().startswith("PXD") else tok
            # normalize PXD
            m = PXD_RE.search(tok.upper())
            acc = m.group(0) if m else tok
            if acc not in seen:
                seen.add(acc)
                found.append(acc)
            continue
        for m in PXD_RE.finditer(line.upper()):
            if m.group(0) not in seen:
                seen.add(m.group(0))
                found.append(m.group(0))
    return found


def list_accession_dirs(root: Path, top: str) -> dict[str, Path]:
    base = root / top
    if not base.is_dir():
        return {}
    out: dict[str, Path] = {}
    for p in base.iterdir():
        if p.is_dir() and PXD_RE.fullmatch(p.name):
            out[p.name] = p
    return out


def _sandbox_kind(folder: Path) -> str:
    has_blocked = (folder / "BLOCKED.md").exists()
    sdrfs = list(folder.glob("*.sdrf.tsv"))
    if has_blocked and sdrfs:
        return "both"
    if has_blocked:
        return "blocked"
    if sdrfs:
        return "draft"
    return "empty"


def _local_paths(ann_dir: Path | None, accession: str) -> tuple[list[str], bool, bool]:
    if ann_dir is None or not ann_dir.is_dir():
        return [], False, False
    files = sorted(
        [p.name for p in ann_dir.glob(f"{accession}.sdrf.tsv")]
        + [p.name for p in ann_dir.glob(f"{accession}-*.sdrf.tsv")]
    )
    blocked = (ann_dir / f"{accession}.BLOCKED.md").exists()
    return files, bool(files), blocked


def _read_sdrf_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    text = path.read_text(errors="replace")
    # Strip BOM
    if text.startswith("\ufeff"):
        text = text[1:]
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return [], []
    # csv with excel tab dialect preserves duplicate headers as-is when using reader
    rows_raw = list(csv.reader(lines, delimiter="\t"))
    header = rows_raw[0]
    rows = rows_raw[1:]
    return header, rows


_BRACKET_RE = re.compile(r"^[^\[]*\[(.*)\]$")


def _bracket_term(header: str) -> str:
    m = _BRACKET_RE.match(header)
    return m.group(1) if m else header


_STANDARD_TERMS: frozenset[str] | None = None


def _standard_term_names() -> frozenset[str]:
    """Lowercased term names from the bundled spec TERMS.tsv (empty if unavailable)."""
    global _STANDARD_TERMS
    if _STANDARD_TERMS is None:
        path = Path(__file__).resolve().parent.parent / "spec" / "sdrf-proteomics" / "TERMS.tsv"
        names: set[str] = set()
        try:
            with path.open(encoding="utf-8") as fh:
                for row in csv.DictReader(fh, delimiter="\t"):
                    if row.get("term"):
                        names.add(row["term"].strip().lower())
        except OSError:
            pass
        _STANDARD_TERMS = frozenset(names)
    return _STANDARD_TERMS


def cheap_sdrf_findings(path: Path) -> list[Finding]:
    """Fast, no-network heuristics on one SDRF file."""
    findings: list[Finding] = []
    try:
        header, rows = _read_sdrf_rows(path)
    except OSError as e:
        return [Finding("unreadable", "blocker", f"cannot read {path.name}: {e}")]

    if not header:
        return [Finding("empty", "blocker", f"{path.name} is empty")]
    if not rows:
        findings.append(Finding("no_rows", "blocker", f"{path.name} has a header but no data rows"))
        return findings

    # Ragged rows
    width = len(header)
    ragged = sum(1 for r in rows if len(r) != width)
    if ragged:
        findings.append(Finding(
            "ragged_rows", "blocker",
            f"{ragged}/{len(rows)} rows do not match header width {width}"))

    # Duplicate header collapse risk: repeated names are fine in TSV, but if
    # values for all template columns are identical, templates were likely collapsed.
    tmpl_idx = [i for i, h in enumerate(header) if h == "comment[sdrf template]"]
    if len(tmpl_idx) >= 2 and rows:
        vals = [rows[0][i] if i < len(rows[0]) else "" for i in tmpl_idx]
        if len(set(vals)) == 1 and vals[0]:
            findings.append(Finding(
                "collapsed_templates", "major",
                f"{len(tmpl_idx)} comment[sdrf template] columns share one value ({vals[0]})"))

    mod_idx = [i for i, h in enumerate(header) if h == "comment[modification parameters]"]
    if len(mod_idx) >= 2 and rows:
        vals = [rows[0][i] if i < len(rows[0]) else "" for i in mod_idx]
        if len(set(vals)) == 1 and vals[0]:
            findings.append(Finding(
                "collapsed_modifications", "major",
                "repeated comment[modification parameters] columns are identical"))

    # Biological replicate all "1" — advisory only.
    # Spec/structure: one source name ↔ one biolrep value; distinct biological
    # samples get distinct sources and often all carry biological replicate=1.
    # Do not treat this as a repair driver (it was flooding Nordic "fix").
    if "characteristics[biological replicate]" in header:
        i = header.index("characteristics[biological replicate]")
        reps = {r[i] for r in rows if i < len(r) and r[i].strip()}
        if reps == {"1"} and len(rows) >= 4:
            src_i = header.index("source name") if "source name" in header else None
            n_src = len({r[src_i] for r in rows if src_i is not None and src_i < len(r)}) if src_i is not None else 0
            if n_src >= 2:
                findings.append(Finding(
                    "biolrep_all_ones", "info",
                    f"all rows use biological replicate=1 with {n_src} distinct source names "
                    "(often correct; verify only if paper describes numbered replicates)"))

    # No factor columns
    factors = [h for h in header if h.lower().startswith("factor value")]
    if not factors and len(rows) >= 2:
        findings.append(Finding(
            "no_factors", "minor",
            "no factor value[*] columns declared"))

    # Placeholder-ish source names only
    if "source name" in header:
        i = header.index("source name")
        sources = {r[i] for r in rows if i < len(r)}
        if sources and all(re.fullmatch(r"PXD\d+-Sample-\d+", s or "") for s in sources):
            findings.append(Finding(
                "generic_source_names", "minor",
                "source names are generic PXD…-Sample-N placeholders"))

    # Fraction identifier must be integers (TERMS); FAIMS CVs do not belong here.
    if "comment[fraction identifier]" in header:
        i = header.index("comment[fraction identifier]")
        bad = sorted({
            r[i] for r in rows
            if i < len(r) and r[i].strip() and not re.fullmatch(r"[0-9]+", r[i].strip())
        })
        if bad:
            sample = ", ".join(bad[:3])
            more = f" (+{len(bad) - 3} more)" if len(bad) > 3 else ""
            findings.append(Finding(
                "non_integer_fraction", "major",
                f"comment[fraction identifier] has non-integer value(s): {sample}{more} "
                "(use integers; put FAIMS CVs in comment[faims compensation voltage])"))

    # Column names are case-sensitive and lowercase in the spec; validators
    # accept e.g. characteristics[CSF volume] silently but reviewers fail it.
    # A miscased *standard* term (characteristics[Organism]) breaks column
    # lookup downstream → major; a custom column keeping an acronym
    # (factor value[TMT set]) is a style issue → minor.
    upper = sorted({h for h in header if h != h.lower()})
    if upper:
        standard = _standard_term_names()
        broken = [h for h in upper if _bracket_term(h).lower() in standard or h.lower() in standard]
        shown = broken or upper
        sample = ", ".join(shown[:3])
        more = f" (+{len(shown) - 3} more)" if len(shown) > 3 else ""
        findings.append(Finding(
            "uppercase_column_name", "major" if broken else "minor",
            f"{'standard ' if broken else ''}column name(s) not lowercase: {sample}{more}"))

    def _col(name: str) -> int | None:
        return header.index(name) if name in header else None

    def _cell(row: list[str], idx: int | None) -> str:
        return row[idx].strip() if idx is not None and idx < len(row) else ""

    file_i = _col("comment[data file]")
    tech_i = _col("comment[technical replicate]")

    # One run = one injection: every row (channel) of a data file shares its
    # technical replicate (sdrf-tools structure: technical-replicate-varies-within-file).
    if file_i is not None and tech_i is not None:
        per_file: dict[str, set[str]] = {}
        for r in rows:
            per_file.setdefault(_cell(r, file_i), set()).add(_cell(r, tech_i))
        varying = sorted(f for f, v in per_file.items() if f and len(v) > 1)
        if varying:
            findings.append(Finding(
                "techrep_varies_within_file", "major",
                f"{len(varying)} data file(s) carry more than one technical replicate "
                f"value (e.g. {varying[0]})"))

    # De-duplication coordinate (format-rules): (source, biological replicate,
    # technical replicate, fraction, label) must be unique across rows.
    src_i = _col("source name")
    if src_i is not None and file_i is not None:
        key_idx = [src_i, _col("characteristics[biological replicate]"), tech_i,
                   _col("comment[fraction identifier]"), _col("comment[label]")]
        seen: Counter[tuple[str, ...]] = Counter(
            tuple(_cell(r, i) for i in key_idx) for r in rows
        )
        dups = [k for k, n in seen.items() if n > 1 and k[0]]
        if dups:
            findings.append(Finding(
                "duplicate_row_coordinate", "major",
                f"{len(dups)} (source, biological replicate, technical replicate, fraction, "
                f"label) coordinate(s) repeat across rows (e.g. source '{dups[0][0]}')"))

    return findings


def load_review_receipts(local_annotations: Path | None) -> tuple[Path, dict] | None:
    """Read the review-gate state for the git repo holding ``local_annotations``.

    Read-only: unlike ``review_gate.review_status`` this never tracks artifacts or
    rewrites/quarantines the state file. Returns ``(repo_root, artifacts)`` or
    ``None`` when there is no git repo or no readable state.
    """
    if local_annotations is None or not local_annotations.is_dir():
        return None
    try:
        from tools import review_gate
        root = review_gate.repository_root(local_annotations)
        path = review_gate.state_path(root)
        state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    except Exception:  # noqa: BLE001 - audit must not fail on gate problems
        return None
    if not isinstance(state, dict) or not isinstance(state.get("artifacts"), dict):
        return (root, {}) if state is None else None
    return root, state["artifacts"]


def review_finding(path: Path, receipts: tuple[Path, dict] | None) -> Finding:
    """Classify one local SDRF against its hash-bound review receipt."""
    if receipts is None:
        return Finding(REVIEW_UNKNOWN, "info",
                       f"{path.name}: review-gate state unavailable (not a git repo or unreadable)")
    root, artifacts = receipts
    from tools.review_gate import artifact_digest
    try:
        rel = path.resolve().relative_to(root).as_posix()
    except ValueError:
        return Finding(REVIEW_UNKNOWN, "info", f"{path.name}: outside the review-gate repository")
    receipt = (artifacts.get(rel) or {}).get("receipt")
    if not isinstance(receipt, dict):
        return Finding(REVIEW_MISSING, "major",
                       f"{path.name}: no independent review receipt — run sdrf-adversarial-review")
    if receipt.get("artifact_sha256") != artifact_digest(path):
        return Finding(REVIEW_STALE, "major",
                       f"{path.name}: changed after its review — re-review before promote")
    report = receipt.get("report")
    if not isinstance(report, dict) or report.get("verdict") != "PASS":
        return Finding(REVIEW_FAILED, "major", f"{path.name}: review receipt is not a PASS")
    who = receipt.get("reviewer", "")
    return Finding(REVIEW_APPROVED, "info", f"{path.name}: review approved ({who})".replace(" ()", ""))


_RETURN_CRITERIA_RE = re.compile(
    r"return criteria|why this is in sandbox|sandbox recommended|cannot be mapped|"
    r"unresolved|blocked for promote",
    re.I,
)


def sandbox_notes_block_promote(sandbox_dir: Path) -> Finding | None:
    """Nordic showcase: sandbox notes.md often records unmet return criteria.

    Those drafts must not auto-``promote`` even when cheap SDRF heuristics are clean.
    """
    notes = sandbox_dir / "notes.md"
    if not notes.is_file():
        return None
    try:
        text = notes.read_text(errors="replace")
    except OSError:
        return None
    if not _RETURN_CRITERIA_RE.search(text):
        return None
    return Finding(
        "sandbox_return_criteria",
        "major",
        "sandbox notes.md records unmet return criteria / why-sandbox — inspect before promote",
    )


def deep_sdrf_probe(path: Path) -> dict:
    """Run structure + score (+ check offline) when --deep is set."""
    out: dict = {"path": str(path)}
    try:
        from tools.structure import check_structure
        findings = check_structure(path)
        out["structure_ok"] = not findings
        out["structure_findings"] = [str(f) for f in findings[:10]]
    except Exception as e:  # noqa: BLE001 - probe must not abort the batch
        out["structure_error"] = str(e)

    try:
        from tools.completeness import score_sdrf
        report = score_sdrf(path)
        # score_sdrf returns an object with .total or similar — be defensive
        total = getattr(report, "total", None)
        if total is None:
            total = getattr(report, "score", None)
        out["score"] = total
        if hasattr(report, "summary") and callable(report.summary):
            out["score_summary"] = report.summary().splitlines()[0][:200]
    except Exception as e:  # noqa: BLE001
        out["score_error"] = str(e)

    try:
        from tools.hallucination import detect_hallucinations
        report = detect_hallucinations(path, verify_online=False)
        out["check_clean"] = bool(getattr(report, "is_clean", False))
        n_hall = len(getattr(report, "hallucinated", []) or [])
        out["hallucinated"] = n_hall
    except Exception as e:  # noqa: BLE001
        out["check_error"] = str(e)

    return out


def choose_action(rec: AccessionAudit) -> str:
    """Map presence + findings to a single recommended action."""
    sev = {f.severity for f in rec.findings}
    has_blocker = "blocker" in sev
    has_major = "major" in sev

    if rec.in_datasets and not rec.in_sandbox and not has_blocker and not has_major:
        return ACT_KEEP
    if rec.in_datasets and rec.in_sandbox:
        # Canonical exists; sandbox leftover
        if rec.sandbox_kind in ("blocked", "empty"):
            return ACT_DELETE_SANDBOX
        return ACT_DELETE_SANDBOX if not has_blocker else ACT_INSPECT
    codes = {f.code for f in rec.findings}
    if "sandbox_return_criteria" in codes:
        # Unmet sandbox return criteria → human inspect, not promote/fix churn
        return ACT_INSPECT

    if rec.in_sandbox and not rec.in_datasets:
        if rec.sandbox_kind == "blocked":
            return ACT_DELETE_SANDBOX if not rec.local_sdrf else ACT_INSPECT
        if rec.sandbox_kind == "empty":
            return ACT_DELETE_SANDBOX
        if rec.sandbox_kind in ("draft", "both"):
            if has_blocker:
                return ACT_REANNOTATE
            if has_major:
                return ACT_FIX
            return ACT_PROMOTE
    if rec.local_sdrf and not rec.in_datasets:
        if has_blocker:
            return ACT_REANNOTATE
        # Content problems first; an unreviewed file with a known defect is "fix".
        if any(f.severity == "major" and f.code not in REVIEW_BLOCKING for f in rec.findings):
            return ACT_FIX
        if codes & REVIEW_BLOCKING:
            return ACT_REVIEW
        return ACT_PROMOTE
    if rec.local_blocked and not rec.in_datasets and not rec.in_sandbox:
        return ACT_INSPECT
    if not rec.in_datasets and not rec.in_sandbox and not rec.local_sdrf:
        return ACT_ANNOTATE
    return ACT_INSPECT


def audit_accession(
    accession: str,
    *,
    datasets: dict[str, Path],
    sandbox: dict[str, Path],
    local_annotations: Path | None,
    deep: bool = False,
    deep_limit_files: int = 2,
    receipts: tuple[Path, dict] | None = None,
    check_review: bool = False,
) -> AccessionAudit:
    rec = AccessionAudit(accession=accession)
    if accession in datasets:
        rec.in_datasets = True
        rec.dataset_files = sorted(p.name for p in datasets[accession].glob("*.sdrf.tsv"))
        rec.classes.append(CLS_DATASETS)
    if accession in sandbox:
        rec.in_sandbox = True
        kind = _sandbox_kind(sandbox[accession])
        rec.sandbox_kind = kind
        rec.sandbox_files = sorted(p.name for p in sandbox[accession].glob("*") if p.is_file())
        rec.classes.append({
            "draft": CLS_SANDBOX_DRAFT,
            "blocked": CLS_SANDBOX_BLOCKED,
            "both": CLS_SANDBOX_BOTH,
            "empty": CLS_SANDBOX_EMPTY,
        }[kind])

    local_files, has_local, has_blocked = _local_paths(local_annotations, accession)
    rec.local_files = local_files
    rec.local_sdrf = has_local
    rec.local_blocked = has_blocked
    if has_local:
        rec.classes.append(CLS_LOCAL_SDRF)
    if has_blocked:
        rec.classes.append(CLS_LOCAL_BLOCKED)
    if not rec.classes:
        rec.classes.append(CLS_MISSING)

    # Cheap findings on preferred SDRF paths (datasets > local > sandbox)
    sdrf_paths: list[Path] = []
    if rec.in_datasets:
        sdrf_paths.extend(sorted(datasets[accession].glob("*.sdrf.tsv")))
    elif has_local and local_annotations is not None:
        sdrf_paths.extend(local_annotations / name for name in local_files)
    elif rec.in_sandbox:
        sdrf_paths.extend(sorted(sandbox[accession].glob("*.sdrf.tsv")))

    for path in sdrf_paths[:3]:
        for finding in cheap_sdrf_findings(path):
            # Tag path in summary for multi-file accessions
            finding = Finding(
                finding.code,
                finding.severity,
                f"{path.name}: {finding.summary}",
            )
            rec.findings.append(finding)

    # Local SDRFs are only promotable once independently reviewed (hash-bound receipt).
    if check_review and has_local and not rec.in_datasets and local_annotations is not None:
        for name in local_files:
            rec.findings.append(review_finding(local_annotations / name, receipts))

    if rec.in_sandbox and rec.sandbox_kind == "blocked" and not rec.in_datasets:
        rec.findings.append(Finding(
            "sandbox_blocked_only", "info",
            "sandbox holds BLOCKED.md only (no SDRF)"))
    if rec.in_sandbox and rec.sandbox_kind == "empty":
        rec.findings.append(Finding(
            "sandbox_empty", "major",
            "sandbox folder exists but has no BLOCKED.md and no SDRF"))
    if rec.in_datasets and rec.in_sandbox:
        rec.findings.append(Finding(
            "sandbox_superseded", "info",
            "datasets/ already has this accession; sandbox copy is leftover"))
    if rec.in_sandbox and accession in sandbox:
        note_finding = sandbox_notes_block_promote(sandbox[accession])
        if note_finding is not None:
            rec.findings.append(note_finding)

    if deep and sdrf_paths:
        rec.deep = {}
        for path in sdrf_paths[:deep_limit_files]:
            rec.deep[path.name] = deep_sdrf_probe(path)
            # Promote deep structure failures into findings
            deep_info = rec.deep[path.name]
            if deep_info.get("structure_ok") is False:
                rec.findings.append(Finding(
                    "structure_fail", "major",
                    f"{path.name}: structure check failed"))
            if deep_info.get("check_clean") is False and deep_info.get("hallucinated", 0) > 0:
                rec.findings.append(Finding(
                    "hallucination", "major",
                    f"{path.name}: {deep_info['hallucinated']} hallucinated term(s)"))

    rec.action = choose_action(rec)
    return rec


def audit_corpus(
    root: Path,
    accessions: list[str],
    *,
    local_annotations: Path | None = None,
    deep: bool = False,
    check_review: bool = True,
) -> CorpusReport:
    root = root.resolve()
    datasets = list_accession_dirs(root, "datasets")
    sandbox = list_accession_dirs(root, "sandbox")
    receipts = load_review_receipts(local_annotations) if check_review else None
    records = [
        audit_accession(
            acc,
            datasets=datasets,
            sandbox=sandbox,
            local_annotations=local_annotations,
            deep=deep,
            receipts=receipts,
            check_review=check_review,
        )
        for acc in accessions
    ]
    counts: Counter[str] = Counter()
    actions: Counter[str] = Counter()
    for r in records:
        for c in r.classes:
            counts[c] += 1
        actions[r.action] += 1
        if r.in_datasets and r.in_sandbox:
            counts["datasets_and_sandbox"] += 1
    return CorpusReport(
        root=str(root),
        n_accessions=len(accessions),
        counts=dict(counts),
        action_counts=dict(actions),
        records=records,
    )


def discover_all_accessions(root: Path) -> list[str]:
    """Union of datasets/ and sandbox/ PXD folders."""
    acc = set(list_accession_dirs(root, "datasets")) | set(list_accession_dirs(root, "sandbox"))
    return sorted(acc)
