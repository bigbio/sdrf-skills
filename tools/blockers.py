"""Why datasets are blocked: the `blockers` of evidence manifests, over one manifest or a corpus.

`sdrf-tools blockers <manifest or dir ...> [--reason CODE] [--json]` counts the blocked manifests per reason and per
`unblock_by`, and lists each one's entries. Directories are searched recursively for *.evidence.json.

Exit codes: 0 when every file was read and is a valid manifest; 1 when a manifest is invalid or a directory holds none;
2 when a file cannot be read or parsed (the others are still reported).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from tools.json_schema import load_schema, manifest_errors

MANIFEST_SUFFIX = ".evidence.json"
_ENTRY = load_schema("evidence-manifest")["properties"]["blockers"]["items"]["properties"]
BLOCKER_REASONS = tuple(_ENTRY["reason"]["enum"])
UNBLOCK_BY = tuple(_ENTRY["unblock_by"]["enum"])


def _shown(text: str) -> str:
    """The text as is when it prints safely on one line, else its escaped form."""
    return text if text.isprintable() else ascii(text)


def collect(paths: Iterable[str | Path], reasons: Iterable[str] | None = None) -> dict[str, Any]:
    """The report `--json` prints. A manifest counts once per reason it lists, however many entries give it."""
    wanted = set(reasons or ())
    files: list[dict[str, Any]] = []
    invalid: dict[str, list[str]] = {}
    unreadable: dict[str, str] = {}
    empty: list[str] = []
    seen: set[Path] = set()
    manifests = 0
    for path in map(Path, paths):
        found = sorted(path.rglob("*" + MANIFEST_SUFFIX)) if path.is_dir() else [path]
        if not found:
            empty.append(str(path))
        for file in found:
            if file.resolve() in seen:
                continue
            seen.add(file.resolve())
            try:
                manifest = json.loads(file.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                unreadable[str(file)] = str(exc)
                continue
            errors = manifest_errors(manifest)
            if errors:
                invalid[str(file)] = errors
                continue
            manifests += 1
            entries = manifest.get("blockers", [])
            if entries and (not wanted or wanted & {entry["reason"] for entry in entries}):
                files.append({"path": str(file), "dataset": manifest["dataset"], "blockers": entries})
    by_reason = Counter(r for item in files for r in {entry["reason"] for entry in item["blockers"]})
    by_who = Counter(w for item in files for w in {entry.get("unblock_by") for entry in item["blockers"]} if w)
    return {
        "manifests": manifests,
        "blocked": len(files),
        "by_reason": {r: by_reason[r] for r in BLOCKER_REASONS},
        "by_unblock_by": {w: by_who[w] for w in UNBLOCK_BY},
        "files": files,
        "invalid": invalid,
        "unreadable": unreadable,
        "empty_directories": empty,
    }


def render(report: dict[str, Any]) -> str:
    lines = [f"{report['manifests']} evidence manifest(s) read; {report['blocked']} blocked."]
    if report["files"]:
        for title, key in (("by reason", "by_reason"), ("can be resolved by", "by_unblock_by")):
            counts = sorted(report[key].items(), key=lambda item: -item[1])
            lines.append(f"{title}: " + ", ".join(f"{n} {name}" for name, n in counts if n))
    for item in report["files"]:
        lines += ["", f"{_shown(item['path'])} ({_shown(item['dataset'])})"]
        for entry in item["blockers"]:
            lines.append(f"  {entry['reason']}: {_shown(entry['detail'])}")
            who = f" ({entry['unblock_by']})" if "unblock_by" in entry else ""
            if "unblock" in entry:
                lines.append(f"    unblock{who}: {_shown(entry['unblock'])}")
            elif who:
                lines.append(f"    unblock by: {entry['unblock_by']}")
            if entry.get("files"):
                lines.append(f"    files: {', '.join(map(_shown, entry['files']))}")
    lines += [f"\n{_shown(path)}: not counted, {len(errors)} problem(s): {errors[0]}"
              for path, errors in report["invalid"].items()]
    lines += [f"\n{_shown(path)}: cannot read: {message}" for path, message in report["unreadable"].items()]
    lines += [f"\nno *{MANIFEST_SUFFIX} found under {_shown(path)}" for path in report["empty_directories"]]
    return "\n".join(lines)


def main(paths: list[str], reasons: list[str] | None = None, as_json: bool = False) -> int:
    report = collect(paths, reasons)
    print(json.dumps(report, indent=2, ensure_ascii=False) if as_json else render(report))
    if report["unreadable"]:
        return 2
    return 1 if report["invalid"] or report["empty_directories"] else 0
