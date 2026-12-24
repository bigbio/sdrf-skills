"""Sources an evidence manifest records as tried and not read (`unavailable`), over one manifest or a corpus.

`sdrf-tools unavailable <manifest or dir ...> [--json]` lists each manifest's entries, counts them per reason and per
transience (derived from the reason: `TRANSIENT_REASONS` in tools/json_schema.py), and names the re-run candidates: the
manifests with at least one transient entry (rate limit, server error, timeout, offline), whose missing source a later
run may read. Directories are searched recursively for *.evidence.json.

Exit codes: 0 when every file was read and is a valid manifest; 1 when a manifest is invalid or a directory holds none;
2 when a file cannot be read or parsed (the others are still reported).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tools.json_schema import TRANSIENT_REASONS, manifest_errors, transience

MANIFEST_SUFFIX = ".evidence.json"
METRIC_VERSION = "unavailable/1"
REASONS = tuple(TRANSIENT_REASONS)
TRANSIENCE = ("transient", "permanent", "unknown")


def _shown(text: str) -> str:
    """The text as is when it prints safely on one line, else its escaped form."""
    return text if text.isprintable() else ascii(text)


@dataclass
class ManifestUnavailable:
    path: str
    dataset: str
    entries: list[dict[str, Any]]

    @property
    def counts(self) -> tuple[Counter[str], Counter[str]]:
        reasons = Counter(entry["reason"] for entry in self.entries)
        kinds = Counter(transience(entry["reason"]) for entry in self.entries)
        return reasons, kinds

    @property
    def rerun(self) -> bool:
        return any(transience(entry["reason"]) == "transient" for entry in self.entries)

    def to_dict(self) -> dict[str, Any]:
        reasons, kinds = self.counts
        return {
            "path": self.path,
            "dataset": self.dataset,
            "rerun": self.rerun,
            "by_reason": {r: reasons[r] for r in REASONS if reasons[r]},
            "by_transience": {k: kinds[k] for k in TRANSIENCE if kinds[k]},
            "entries": [{**entry, "transience": transience(entry["reason"])} for entry in self.entries],
        }

    def render(self) -> list[str]:
        reasons, _ = self.counts
        lines = [f"{_shown(self.path)} ({_shown(self.dataset)}): {len(self.entries)} unavailable; "
                 + ", ".join(f"{reasons[r]} {r}" for r in REASONS if reasons[r])]
        for entry in self.entries:
            details = [f"HTTP {entry['http_status']}" if "http_status" in entry else "",
                       f"{entry['attempts']} attempt(s)" if "attempts" in entry else "",
                       entry.get("tried_at", "")]
            line = f"  {transience(entry['reason'])}  {entry['reason']}  {_shown(entry['location'])}"
            extra = ", ".join(d for d in details if d)
            lines.append(line + (f" ({extra})" if extra else ""))
            if entry.get("columns"):
                lines.append(f"    columns: {', '.join(_shown(c) for c in entry['columns'])}")
            if "fallback" in entry:
                lines.append(f"    fallback: {_shown(entry['fallback'])}")
            if "note" in entry:
                lines.append(f"    note: {_shown(entry['note'])}")
        return lines


@dataclass
class UnavailableReport:
    manifests: int = 0
    files: list[ManifestUnavailable] = field(default_factory=list)
    invalid: dict[str, list[str]] = field(default_factory=dict)
    unreadable: dict[str, str] = field(default_factory=dict)
    empty: list[str] = field(default_factory=list)

    def totals(self) -> tuple[Counter[str], Counter[str]]:
        reasons: Counter[str] = Counter()
        kinds: Counter[str] = Counter()
        for item in self.files:
            r, k = item.counts
            reasons += r
            kinds += k
        return reasons, kinds

    @property
    def rerun_candidates(self) -> list[str]:
        return [item.path for item in self.files if item.rerun]

    @property
    def exit_code(self) -> int:
        if self.unreadable:
            return 2
        return 1 if self.invalid or self.empty else 0

    def to_dict(self) -> dict[str, Any]:
        reasons, kinds = self.totals()
        return {
            "schema_version": 1,
            "metric_version": METRIC_VERSION,
            "manifests": self.manifests,
            "with_unavailable": len(self.files),
            "entries": sum(len(item.entries) for item in self.files),
            "by_reason": {r: reasons[r] for r in REASONS},
            "by_transience": {k: kinds[k] for k in TRANSIENCE},
            "rerun_candidates": self.rerun_candidates,
            "files": [item.to_dict() for item in self.files],
            "invalid": self.invalid,
            "unreadable": self.unreadable,
            "empty_directories": self.empty,
        }

    def render(self) -> str:
        reasons, kinds = self.totals()
        entries = sum(len(item.entries) for item in self.files)
        lines = [(f"{self.manifests} evidence manifest(s) read; {len(self.files)} record unavailable sources, "
                  f"{entries} entries.")]
        if entries:
            lines.append("by reason: " + ", ".join(f"{reasons[r]} {r}" for r in REASONS if reasons[r]))
            lines.append("by transience: " + ", ".join(f"{kinds[k]} {k}" for k in TRANSIENCE))
        for item in self.files:
            lines += ["", *item.render()]
        candidates = self.rerun_candidates
        lines += ["", f"re-run candidates (at least one transient entry): {len(candidates)}"]
        lines += [f"  {_shown(path)}" for path in candidates]
        lines += [f"\n{_shown(path)}: not counted, {len(errors)} problem(s): {errors[0]}"
                  for path, errors in self.invalid.items()]
        lines += [f"\n{_shown(path)}: cannot read: {message}" for path, message in self.unreadable.items()]
        lines += [f"\nno *{MANIFEST_SUFFIX} found under {_shown(path)}" for path in self.empty]
        return "\n".join(lines)


def collect(paths: Iterable[str | Path]) -> UnavailableReport:
    """Read manifests, given as files or as directories searched recursively for *.evidence.json; each file once."""
    report = UnavailableReport()
    seen: set[Path] = set()
    for path in map(Path, paths):
        if path.is_dir():
            found = sorted(path.rglob("*" + MANIFEST_SUFFIX))
            if not found:
                report.empty.append(str(path))
        else:
            found = [path]
        for file in found:
            if file.resolve() in seen:
                continue
            seen.add(file.resolve())
            try:
                manifest = json.loads(file.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                report.unreadable[str(file)] = str(exc)
                continue
            errors = manifest_errors(manifest)
            if errors:
                report.invalid[str(file)] = errors
                continue
            report.manifests += 1
            if manifest.get("unavailable"):
                report.files.append(ManifestUnavailable(str(file), manifest["dataset"], manifest["unavailable"]))
    return report


def main(paths: list[str], as_json: bool = False) -> int:
    report = collect(paths)
    print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False) if as_json else report.render())
    return report.exit_code
