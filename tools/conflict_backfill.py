"""Backfill structured `conflict` entries into evidence manifests that describe source disagreements in prose.

Three stages; only the first and the last are code, because only reading the prose can say what each source gave:

1. ``candidates``: list the claims whose evidence (or a limitation or uncertainty naming the claim's column)
   describes a disagreement, as a JSON-lines worklist, with the rule the column's class suggests.
2. proposals: an agent reads each candidate and writes one JSON line per candidate, either
   ``{"decision": "none"}`` or ``{"decision": "conflict", "conflict": {...}}``
   (skills/sdrf-annotate/references/conflict-backfill.md).
3. ``apply``: check each proposal and write the patched manifests to an output directory (or, with
   ``--in-place``, over the originals). A proposal is refused when its claim moved or already has a conflict,
   when an observed value does not occur in the manifest's own text (the claim's value and evidence, the
   limitations and the uncertainties), when it cites a source the manifest does not define, or when the patched
   manifest has a schema error the original did not have. Nothing else in the manifest changes, apart from adding
   a cited source to the claim's source_ids when an observation needs it.

The SDRF is never touched, so artifact_sha256 still matches and `sdrf-tools provenance check` passes as before.
Stdlib only.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from tools.json_schema import (
    _fold,
    _location_columns,
    manifest_errors,
    manifest_warnings,
)

DISAGREEMENT = re.compile(r"\b(disagree\w*|contradict\w*|conflict\w*|discrepan\w*|inconsisten\w*)\b", re.IGNORECASE)

# Column-name fragments -> the rule their class follows (gather-context.md, Weighing the sources and 1.6). The label
# column is left out on purpose: its reagent and plex are `search`, its channel map is `design`.
RULE_BY_COLUMN = (
    ("instrument", "acquisition"), ("collision energy", "acquisition"), ("dissociation method", "acquisition"),
    ("data acquisition method", "acquisition"), ("ms2 mass analyzer", "acquisition"),
    ("modification parameters", "search"), ("precursor mass tolerance", "search"),
    ("fragment mass tolerance", "search"),
    ("cleavage agent", "preparation"),
    ("organism part", "sample"), ("organism", "sample"), ("cell type", "sample"), ("cell line", "sample"),
    ("disease", "sample"), ("sex", "sample"), ("age", "sample"), ("developmental stage", "sample"),
    ("ethnicity", "sample"), ("individual", "sample"),
    ("source name", "design"), ("biological replicate", "design"), ("technical replicate", "design"),
    ("fraction identifier", "design"), ("factor value", "design"), ("data file", "design"),
)


class BackfillError(ValueError):
    """Unreadable input."""


def suggested_rule(column: str) -> str | None:
    folded = _fold(column)
    if "factor value" in folded:
        return "design"
    inner = folded.split("[", 1)[1].rstrip("]") if "[" in folded else folded
    for fragment, rule in RULE_BY_COLUMN:
        if re.search(rf"\b{re.escape(fragment)}\b", inner):
            return rule
    return None


def _load(path: Path) -> dict[str, Any]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise BackfillError(f"cannot read {path}: {e}") from e
    if not isinstance(manifest, dict) or not isinstance(manifest.get("claims"), list):
        raise BackfillError(f"{path} is not an evidence manifest (no claims list)")
    return manifest


def _texts(entries: Any) -> list[str]:
    if not isinstance(entries, list):
        return []
    return [entry if isinstance(entry, str) else json.dumps(entry, ensure_ascii=False) for entry in entries]


def _names(text: str, columns: list[str]) -> bool:
    folded = re.sub(r"\s*([\[\]])\s*", r"\1", _fold(text))
    return any(re.sub(r"\s*([\[\]])\s*", r"\1", _fold(column)) in folded for column in columns)


def manifest_files(paths: Iterable[str | Path]) -> list[Path]:
    found: list[Path] = []
    for path in map(Path, paths):
        found.extend(sorted(path.rglob("*.evidence.json")) if path.is_dir() else [path])
    return found


def candidates(paths: Iterable[str | Path]) -> list[dict[str, Any]]:
    """One worklist item per claim whose disagreement is described only in prose."""
    items: list[dict[str, Any]] = []
    for path in manifest_files(paths):
        manifest = _load(path)
        sources = [s for s in manifest.get("sources", []) if isinstance(s, dict)]
        limitations = [t for t in _texts(manifest.get("limitations")) if DISAGREEMENT.search(t)]
        uncertainties = [t for t in _texts(manifest.get("uncertainties")) if DISAGREEMENT.search(t)]
        for index, claim in enumerate(manifest["claims"]):
            if not isinstance(claim, dict) or "conflict" in claim or not isinstance(claim.get("location"), str):
                continue
            columns = _location_columns(claim)
            evidence = claim.get("evidence") if isinstance(claim.get("evidence"), str) else ""
            related_limitations = [t for t in limitations if _names(t, columns)]
            related_uncertainties = [t for t in uncertainties if _names(t, columns)]
            if not (DISAGREEMENT.search(evidence) or related_limitations or related_uncertainties):
                continue
            rules = {suggested_rule(column) for column in columns} - {None}
            items.append({
                "manifest": str(path),
                "dataset": manifest.get("dataset"),
                "claim_index": index,
                "claim_id": claim.get("id"),
                "location": claim["location"],
                "value": claim.get("value"),
                "source_ids": claim.get("source_ids"),
                "sources": [{k: s.get(k) for k in ("id", "kind", "location")} for s in sources],
                "evidence": evidence,
                "locators": claim.get("locators", {}),
                "limitations": related_limitations,
                "uncertainties": related_uncertainties,
                "suggested_rule": rules.pop() if len(rules) == 1 else None,
            })
    return items


def _layout(original: str) -> tuple[int | None, bool] | None:
    """The json.dumps settings (indent, ensure_ascii) that reproduce the original file, so that a backfill diff
    shows only the added conflict; None for a hand-formatted file no setting reproduces."""
    parsed = json.loads(original)
    body = original.rstrip("\n")
    for indent in (2, 1, 4, None):
        for ensure_ascii in (False, True):
            if json.dumps(parsed, indent=indent, ensure_ascii=ensure_ascii) == body:
                return indent, ensure_ascii
    return None


def _dump(manifest: dict[str, Any], original: str) -> str:
    """Write the manifest the way the original was written (indent, escaped or raw non-ASCII, final newline)."""
    indent, ensure_ascii = _layout(original) or (2, False)
    text = json.dumps(manifest, indent=indent, ensure_ascii=ensure_ascii)
    return text + "\n" if original.endswith("\n") else text


def _grounded(value: str, corpus: str) -> bool:
    return _fold(value) in corpus if value.strip() else False


def apply(proposals: Iterable[dict[str, Any]], out_dir: str | Path | None = None, root: str | Path | None = None,
          in_place: bool = False, allow_reformat: bool = False) -> dict[str, Any]:
    """Apply proposals; return a report. With out_dir, patched manifests are written under it at their path
    relative to root (default: the current directory); with in_place, over the originals. A hand-formatted
    manifest that json.dumps cannot reproduce is refused unless allow_reformat (it would be rewritten with
    indent 2, so the diff would show more than the added conflicts)."""
    if (out_dir is None) == (not in_place):
        raise BackfillError("give exactly one of out_dir or in_place")
    root_path = Path(root).resolve() if root else Path.cwd().resolve()
    by_manifest: dict[str, list[dict[str, Any]]] = {}
    for proposal in proposals:
        by_manifest.setdefault(str(proposal.get("manifest")), []).append(proposal)
    report: dict[str, Any] = {"applied": [], "refused": [], "no_conflict": 0, "written": []}
    for manifest_path, items in sorted(by_manifest.items()):
        path = Path(manifest_path)
        manifest = _load(path)
        original_text = path.read_text(encoding="utf-8-sig")
        if not allow_reformat and _layout(original_text) is None:
            report["refused"].extend({"manifest": manifest_path, "claim_index": p.get("claim_index"),
                                      "reason": "hand-formatted manifest: writing it would reformat the whole file "
                                                "(pass --allow-reformat to accept that)"}
                                     for p in items if p.get("decision") != "none")
            report["no_conflict"] += sum(1 for p in items if p.get("decision") == "none")
            continue
        before = set(manifest_errors(manifest))
        known = {s.get("id") for s in manifest.get("sources", []) if isinstance(s, dict)}
        corpus_parts = _texts(manifest.get("limitations")) + _texts(manifest.get("uncertainties"))
        changed: list[dict[str, Any]] = []
        for proposal in items:
            where = {"manifest": manifest_path, "claim_index": proposal.get("claim_index")}
            if proposal.get("decision") == "none":
                report["no_conflict"] += 1
                continue

            def refuse(reason: str, where: dict[str, Any] = where) -> None:
                report["refused"].append({**where, "reason": reason})

            index = proposal.get("claim_index")
            if proposal.get("decision") != "conflict" or not isinstance(proposal.get("conflict"), dict):
                refuse("decision must be 'none' or 'conflict' with a conflict object")
                continue
            if not isinstance(index, int) or not 0 <= index < len(manifest["claims"]):
                refuse("claim_index is not a claim of this manifest")
                continue
            claim = manifest["claims"][index]
            if not isinstance(claim, dict) or claim.get("location") != proposal.get("location"):
                refuse("the claim at claim_index has another location: the manifest changed since the worklist")
                continue
            if "conflict" in claim:
                refuse("the claim already has a conflict")
                continue
            conflict = proposal["conflict"]
            observations = conflict.get("observations") if isinstance(conflict.get("observations"), list) else []
            corpus = _fold(" ".join([str(claim.get("value", "")), str(claim.get("evidence", "")),
                                     json.dumps(claim.get("locators", {}), ensure_ascii=False), *corpus_parts]))
            ungrounded = [o.get("value") for o in observations
                          if isinstance(o, dict) and not (isinstance(o.get("value"), str)
                                                          and _grounded(o["value"], corpus))]
            if ungrounded:
                refuse(f"observed value(s) not found in the manifest's text: {', '.join(map(ascii, ungrounded))}")
                continue
            cited = [o.get("source_id") for o in observations if isinstance(o, dict)]
            unknown = [s for s in cited if s not in known]
            if unknown:
                refuse(f"source id(s) not in sources[].id: {', '.join(map(ascii, unknown))}")
                continue
            patched_claim = dict(claim)
            added = [s for s in dict.fromkeys(cited) if s not in claim.get("source_ids", [])]
            if added:
                patched_claim["source_ids"] = [*claim.get("source_ids", []), *added]
            patched_claim["conflict"] = conflict
            trial = dict(manifest)
            trial["claims"] = [*manifest["claims"][:index], patched_claim, *manifest["claims"][index + 1:]]
            new_errors = sorted(set(manifest_errors(trial)) - before)
            if new_errors:
                refuse("the patched manifest has new schema errors: " + "; ".join(new_errors))
                continue
            manifest = trial
            entry = {**where, "location": claim["location"], "rule": conflict.get("rule"),
                     "status": conflict.get("status")}
            if added:
                entry["added_source_ids"] = added
            changed.append(entry)
        if not changed:
            continue
        warnings = [w for w in manifest_warnings(manifest)
                    if any(w.startswith(f"claims[{c['claim_index']}].conflict") for c in changed)]
        target = path if in_place else Path(out_dir) / path.resolve().relative_to(root_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(_dump(manifest, original_text), encoding="utf-8")
        report["applied"].extend(changed)
        report["written"].append({"path": str(target), "warnings": warnings})
    return report


def _read_jsonl(path: str) -> list[dict[str, Any]]:
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise BackfillError(f"cannot read {path}: {e}") from e
    items = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip():
            try:
                items.append(json.loads(line))
            except ValueError as e:
                raise BackfillError(f"{path} line {number}: {e}") from e
    return items


def run_cli(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="sdrf-tools conflict-backfill", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("candidates", help="Write the worklist (JSON lines) of claims with a disagreement in prose")
    c.add_argument("paths", nargs="+", help="Evidence manifests or directories to search")
    a = sub.add_parser("apply", help="Check proposals and write the patched manifests")
    a.add_argument("proposals", help="Proposals, JSON lines ('-' for stdin)")
    target = a.add_mutually_exclusive_group(required=True)
    target.add_argument("--out-dir", help="Write patched manifests here, at their path relative to --root")
    target.add_argument("--in-place", action="store_true", help="Overwrite the original manifests")
    a.add_argument("--root", default=None, help="Root the manifest paths are taken relative to (default: cwd)")
    a.add_argument("--allow-reformat", action="store_true",
                   help="Also write hand-formatted manifests, re-indented with 2 spaces")
    args = parser.parse_args(argv)
    try:
        if args.command == "candidates":
            for item in candidates(args.paths):
                print(json.dumps(item, ensure_ascii=False))
            return 0
        report = apply(_read_jsonl(args.proposals), out_dir=args.out_dir, root=args.root, in_place=args.in_place,
                       allow_reformat=args.allow_reformat)
    except BackfillError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps({"applied": len(report["applied"]), "refused": len(report["refused"]),
                      "no_conflict": report["no_conflict"], "manifests_written": len(report["written"])}))
    for item in report["refused"]:
        print(f"refused: {item['manifest']} claims[{item['claim_index']}]: {item['reason']}", file=sys.stderr)
    for item in report["written"]:
        for warning in item["warnings"]:
            print(f"warning: {item['path']}: {warning}", file=sys.stderr)
    return 1 if report["refused"] else 0
