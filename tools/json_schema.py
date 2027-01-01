"""Load and apply the JSON Schemas in tools/schemas/: the evidence manifest, the review report,
the provenance record, the template-completeness report, the QC report, the survival report and the
unavailable report.

The review gate runs under a bare ``python3`` from a Claude Code Stop hook, so this module is
stdlib-only. It implements the subset of JSON Schema (draft 2020-12) the bundled schemas use and
refuses any other keyword, so a schema edit cannot add a rule that is silently not enforced.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"
SCHEMAS = {
    "evidence-manifest": SCHEMA_DIR / "evidence-manifest.schema.json",
    "review-report": SCHEMA_DIR / "review-report.schema.json",
    "provenance-record": SCHEMA_DIR / "provenance-record.schema.json",
    "template-completeness": SCHEMA_DIR / "template-completeness.schema.json",
    "qc-report": SCHEMA_DIR / "qc-report.schema.json",
    "survival-report": SCHEMA_DIR / "survival-report.schema.json",
    "unavailable-report": SCHEMA_DIR / "unavailable-report.schema.json",
}
NON_BLANK = r"\S"

_ANNOTATIONS = {"$schema", "$id", "$comment", "title", "description", "examples"}
_SUPPORTED = {
    "type", "const", "enum", "properties", "required", "additionalProperties",
    "items", "minItems", "minLength", "minProperties", "pattern", "if", "then", "else", "allOf", "minimum", "maximum",
}
_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    # Draft 2020-12 counts a number with no fractional part, such as 500.0, as an integer.
    "integer": lambda v: (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, float) and v.is_integer()),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "null": lambda v: v is None,
}


def check_supported(schema: dict[str, Any] | bool, path: str = "(root)") -> None:
    """Raise ValueError if the schema, or any schema nested in it, uses a keyword not implemented here.

    A boolean schema is accepted wherever a schema may stand: `false` forbids a property."""
    if isinstance(schema, bool):
        return
    unknown = set(schema) - _SUPPORTED - _ANNOTATIONS
    if unknown:
        raise ValueError(f"Unsupported schema keyword(s) at {path}: {', '.join(sorted(unknown))}")
    if "then" in schema and "if" not in schema:
        raise ValueError(f"'then' without 'if' at {path}")
    if "else" in schema and "if" not in schema:
        raise ValueError(f"'else' without 'if' at {path}")
    types = schema.get("type", [])
    bad_types = set(types if isinstance(types, list) else [types]) - set(_TYPES)
    if bad_types:
        raise ValueError(f"Unsupported type(s) at {path}: {', '.join(sorted(bad_types))}")
    for name, sub in schema.get("properties", {}).items():
        check_supported(sub, f"{path}.properties.{name}")
    for key in ("items", "additionalProperties", "if", "then", "else"):
        if isinstance(schema.get(key), (dict, bool)):
            check_supported(schema[key], f"{path}.{key}")
    for index, sub in enumerate(schema.get("allOf", [])):
        check_supported(sub, f"{path}.allOf[{index}]")


def load_schema(name: str) -> dict[str, Any]:
    if name not in SCHEMAS:
        raise ValueError(f"Unknown schema '{name}'; choose one of: {', '.join(sorted(SCHEMAS))}")
    schema = json.loads(SCHEMAS[name].read_text(encoding="utf-8"))
    check_supported(schema)
    return schema


def _json_equal(a: Any, b: Any) -> bool:
    # JSON keeps booleans and numbers apart; Python's True == 1 does not.
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    return a == b


def _show(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value)


def schema_errors(schema: dict[str, Any] | bool, instance: Any, path: str = "") -> list[str]:
    """Return one message per violation, each prefixed with its dotted path in the instance."""
    where = path or "document"
    if isinstance(schema, bool):
        return [] if schema else [f"{where} is not allowed"]

    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_TYPES[t](instance) for t in types):
            article = "an" if types[0][0] in "aeiou" else "a"
            return [f"{where} must be {article} {' or '.join(types)}"]
    if "const" in schema and not _json_equal(instance, schema["const"]):
        return [f"{where} must be {_show(schema['const'])}"]
    if "enum" in schema and not any(_json_equal(instance, v) for v in schema["enum"]):
        return [f"{where} must be one of: {', '.join(sorted(map(_show, schema['enum'])))}"]

    errors: list[str] = []
    if "if" in schema:
        branch = "then" if not schema_errors(schema["if"], instance, path) else "else"
        if branch in schema:
            errors.extend(schema_errors(schema[branch], instance, path))
    for sub in schema.get("allOf", []):
        errors.extend(schema_errors(sub, instance, path))
    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            errors.append(f"{where} must have at least {schema['minLength']} character(s)")
        pattern = schema.get("pattern")
        if pattern is not None and not re.search(pattern, instance):
            errors.append(f"{where} must not be blank" if pattern == NON_BLANK else f"{where} must match {pattern}")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{where} must be at least {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{where} must be at most {schema['maximum']}")
    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            errors.append(f"{where} must have at least {schema['minItems']} item(s)")
        if "items" in schema:
            for index, item in enumerate(instance):
                errors.extend(schema_errors(schema["items"], item, f"{path}[{index}]"))
    if isinstance(instance, dict):
        prefix = f"{path}." if path else ""
        if len(instance) < schema.get("minProperties", 0):
            errors.append(f"{where} must have at least {schema['minProperties']} propert"
                          + ("y" if schema["minProperties"] == 1 else "ies"))
        for name in schema.get("required", []):
            if name not in instance:
                errors.append(f"{prefix}{name} is required")
        properties = schema.get("properties", {})
        for name, value in instance.items():
            if name in properties:
                errors.extend(schema_errors(properties[name], value, f"{prefix}{name}"))
            elif schema.get("additionalProperties", True) is False:
                errors.append(f"{prefix}{name} is not allowed")
            elif isinstance(schema.get("additionalProperties"), dict):
                errors.extend(schema_errors(schema["additionalProperties"], value, f"{prefix}{name}"))
    return errors


SOURCE_KINDS = (
    "repository", "publication", "supplementary", "code-repository", "data-repository", "search-output",
    "raw-file", "biosample", "ontology", "specification", "correction", "curation-note",
)
"""The fixed `sources[].kind` values (skills/sdrf-annotate/references/gather-context.md). Another value is a
warning, not an error, so that manifests written before the list existed stay valid."""


def manifest_warnings(manifest: Any) -> list[str]:
    """Advisories that do not make a manifest invalid (`sdrf-tools schema-check` prints them): source kinds,
    then claim observations, then conflict entries, then unavailable sources. Keep this the single entry point and add new advisories as private helpers: a
    second definition would silently replace this one (tests/test_json_schema.py checks there is one)."""
    return (_kind_warnings(manifest) + _observation_warnings(manifest) + _conflict_warnings(manifest)
            + _unavailable_warnings(manifest) + _blocker_warnings(manifest))


def _kind_warnings(manifest: Any) -> list[str]:
    """A source kind outside SOURCE_KINDS."""
    if not isinstance(manifest, dict) or not isinstance(manifest.get("sources"), list):
        return []
    warnings = []
    for index, source in enumerate(manifest["sources"]):
        kind = source.get("kind") if isinstance(source, dict) else None
        if isinstance(kind, str) and kind not in SOURCE_KINDS:
            # ascii() quotes and escapes the value, so a kind with control or non-ASCII characters can neither
            # break the diagnostic line nor fail on an ASCII-only stdout.
            warnings.append(f"sources[{index}].kind {ascii(kind)} is not one of: {', '.join(SOURCE_KINDS)}")
    return warnings


def manifest_errors(manifest: Any) -> list[str]:
    """Schema errors of an evidence manifest, plus the rules a JSON Schema cannot state: claims that
    cite a source id the manifest does not define, locator keys and observation source ids that are not
    cited sources, the cross-references of `conflict` entries, the scope rules of `sdrf-tools manifest-scope` (which apply only to claims that have `scope`), the dates of `unavailable` entries, and
    `blockers` entries that cite a source id the manifest does not define."""
    errors = schema_errors(load_schema("evidence-manifest"), manifest)
    if errors or not isinstance(manifest, dict):
        return errors
    known = {source["id"] for source in manifest["sources"]}
    for index, claim in enumerate(manifest["claims"]):
        for source_id in claim["source_ids"]:
            if source_id not in known:
                errors.append(f"claims[{index}].source_ids cites '{source_id}', which is not in sources[].id")
        for source_id in claim.get("locators", {}):
            if source_id not in claim["source_ids"]:
                errors.append(f"claims[{index}].locators has key '{source_id}', which is not in this claim's source_ids")
        for obs_index, observation in enumerate(claim.get("observations", [])):
            if observation["source_id"] not in claim["source_ids"]:
                errors.append(f"claims[{index}].observations[{obs_index}].source_id {observation['source_id']!a} "
                              "is not in this claim's source_ids")
    for index, entry in enumerate(manifest.get("unavailable", [])):
        if "tried_at" in entry and parse_iso_time(entry["tried_at"]) is None:
            errors.append(f"unavailable[{index}].tried_at {entry['tried_at']!a} is not a valid date and time")
    for index, entry in enumerate(manifest.get("blockers", [])):
        for source_id in entry.get("source_ids", []):
            if source_id not in known:
                errors.append(f"blockers[{index}].source_ids cites {source_id!a}, which is not in sources[].id")
    return errors + _conflict_errors(manifest) + _scope_errors(manifest)


TRANSIENT_REASONS = {
    "rate-limited": True,
    "server-error": True,
    "timeout": True,
    "paywall": False,
    "not-found": False,
    "captcha": False,
    "offline": True,
    "other": None,
}
"""`unavailable[].reason` -> whether the failure is transient: True (a later run may read the source), False (it will
not, without a person: closed access, a dead link, a bot check) or None (`other`: unknown). Derived, never stored, so
the mapping can change without rewriting manifests. The keys are the schema's enum, in its order."""


def transience(reason: str) -> str:
    """'transient', 'permanent' or 'unknown' for an `unavailable[].reason`."""
    flag = TRANSIENT_REASONS.get(reason)
    return "unknown" if flag is None else "transient" if flag else "permanent"


def parse_iso_time(text: str) -> datetime | None:
    """An ISO 8601 date and time with Z or an offset as an aware datetime, else None. Python 3.10's fromisoformat
    takes no Z and only 3 or 6 fraction digits, so the Z is rewritten and the fraction dropped."""
    text = re.sub(r"\.\d+(?=(Z|z|[+-]\d{2}:\d{2})$)", "", text)
    try:
        moment = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _scope_errors(manifest: dict[str, Any]) -> list[str]:
    """The scope rules. The bundled validator has no `oneOf` or `dependentRequired`, and uniqueness
    and cross-references are beyond JSON Schema anyway, so they are checked here."""
    # Imported here: manifest_coverage imports this module, and review_gate loads this module as a
    # plain script, where only schema_errors is used. Sharing the normaliser keeps manifest-coverage
    # and manifest-scope agreeing on what a column header is.
    from tools.manifest_coverage import _normalise

    errors: list[str] = []
    analysis_ids = [analysis["id"] for analysis in manifest.get("analyses", [])]
    for index, analysis_id in enumerate(analysis_ids):
        if analysis_id in analysis_ids[:index]:
            errors.append(f"analyses[{index}].id '{analysis_id}' is not unique")
    first_with_id: dict[str, int] = {}
    scoped = False
    for index, claim in enumerate(manifest["claims"]):
        where = f"claims[{index}]"
        claim_id = claim.get("id")
        if claim_id is not None:
            if claim_id in first_with_id:
                errors.append(f"{where}.id '{claim_id}' is already used by claims[{first_with_id[claim_id]}]")
            else:
                first_with_id[claim_id] = index
        scope = claim.get("scope")
        if scope is None:
            continue
        scoped = True
        if claim_id is None:
            errors.append(f"{where}.id is required when the claim has scope")
        if ("all_rows" in scope) == ("runs" in scope):
            errors.append(f"{where}.scope needs exactly one of all_rows or runs")
        if "all_rows" in scope and "expected_rows" not in scope:
            errors.append(f"{where}.scope.expected_rows is required with all_rows")
        if "expected_rows" in scope and "all_rows" not in scope:
            errors.append(f"{where}.scope.expected_rows is allowed only with all_rows")
        for run_index, run in enumerate(scope.get("runs", [])):
            if "label" in run and "all_labels" in run:
                errors.append(f"{where}.scope.runs[{run_index}] has both label and all_labels")
        if "analysis" in scope and scope["analysis"] not in analysis_ids:
            errors.append(f"{where}.scope.analysis '{scope['analysis']}' is not declared in analyses[].id")
        if _normalise(scope["column"]) not in _normalise(claim["location"]):
            errors.append(
                f"{where}.scope.column '{scope['column']}' does not occur in its location; "
                "manifest-coverage reads location, so the two must name the same column"
            )
    if scoped and "artifact_sha256" not in manifest:
        errors.append("artifact_sha256 is required when a claim has scope")
    return errors


CONFLICT_RULES = {
    "sample": "sample metadata: the authors' per-sample table > paper text > archive sample protocol > archive structured fields; "
              "for the origin of a cell line: Cellosaurus > cell bank > paper that describes the line > the authors",
    "acquisition": "acquisition: raw-file header > paper Methods > archive protocols > archive structured fields",
    "search": "search settings, label reagent and plex: deposited parameter file > paper Methods > archive data-processing protocol > archive structured fields",
    "preparation": "preparation (cleavage agent): paper Methods > archive sample protocol > deposited parameter file (a check only; a different search rule is recorded separately) > archive structured fields",
    "design": "design and run mapping: the authors' design, sample or channel sheet > paper > archive protocols > reconstruction from result tables > file names",
    "specification": "the SDRF specification or template fixes the value, whatever the sources say",
    "correction": "a person's correction (e.g. in a pull request) overrides the sources it corrects",
}
"""The `claims[].conflict.rule` ids: the column class whose source order applies (the precedence table in
skills/sdrf-annotate/references/gather-context.md, Weighing the sources; ids in section 1.6), plus two overrides. Another id is a
warning, not an error, so a manifest written against a newer list still validates."""

ERROR_CLASSES = {
    "record": "the SDRF value stands; the evidence manifest or provenance record is wrong or incomplete",
    "sample-mapping": "a sample, run, file or channel belongs to another sample or preparation, or a sample has no name of its own",
    "design-structure": "replicate, fraction, pooling or factor structure does not describe the experiment, or multiplex rows are missing",
    "spec-format": "right content, wrong form or place: encoding, column, template, or not available against not applicable",
    "wrong-accession": "label and accession name different terms",
    "term-granularity": "right concept, wrong level: coarser or finer than the evidence supports",
    "omission": "a source gives the value, and it stands nowhere in the SDRF",
    "weaker-source": "the value comes from a source that a better one contradicts or a fact refutes, and it is no open question",
    "source-misread": "the source the value rests on gives another value",
    "unsupported-value": "no source gives the value, or none can be named: invented, defaulted or inferred without saying so",
    "other": "none of the above; the finding's message says what it is",
}
"""`findings[].error_class` of a review report and a provenance record: how the value went wrong, next to `category`
(what the finding is about), `severity` and `location`. The first class that fits applies, in this order. The enums in
review-report.schema.json and provenance-record.schema.json repeat the ids. The class says what the reviewer found,
not that the finding was right: a finding is a confirmed error once a later entry resolves it as fixed or
set-not-available."""


def report_warnings(report: Any) -> list[str]:
    """Problems of a valid review report worth a look, not errors, so reports written before the classes stay valid."""
    findings = report.get("findings") if isinstance(report, dict) else None
    if not isinstance(findings, list):
        return []
    return [f"findings[{i}] has no error_class (one of: {', '.join(ERROR_CLASSES)})"
            for i, finding in enumerate(findings) if isinstance(finding, dict) and "error_class" not in finding]


RESERVED_WORDS = ("not available", "not applicable")


def _fold(value: str) -> str:
    """Case and runs of whitespace do not make two values differ."""
    return " ".join(value.split()).casefold()


def _conflict_errors(manifest: dict[str, Any]) -> list[str]:
    """Cross-references inside `claims[].conflict` that a JSON Schema cannot state. These are errors: a
    conflict entry that contradicts its own claim, or cites a source the claim does not, records nothing
    a reviewer can trust."""
    errors: list[str] = []
    for index, claim in enumerate(manifest["claims"]):
        conflict = claim.get("conflict")
        if conflict is None:
            continue
        where = f"claims[{index}].conflict"
        for obs_index, observation in enumerate(conflict["observations"]):
            if observation["source_id"] not in claim["source_ids"]:
                errors.append(f"{where}.observations[{obs_index}].source_id {observation['source_id']!a} "
                              "is not in this claim's source_ids")
        for rej_index, rejected in enumerate(conflict.get("rejected", [])):
            said = {_fold(o["value"]) for o in conflict["observations"] if o["source_id"] == rejected["source_id"]}
            if not said:
                errors.append(f"{where}.rejected[{rej_index}].source_id {rejected['source_id']!a} "
                              "is not in this conflict's observations")
            elif _fold(rejected["value"]) not in said:
                errors.append(f"{where}.rejected[{rej_index}].value {rejected['value']!a} is not what "
                              f"observations give for {rejected['source_id']!a}")
            elif _fold(rejected["value"]) == _fold(conflict["chosen"]):
                errors.append(f"{where}.rejected[{rej_index}].value {rejected['value']!a} is the chosen value")
        if _fold(conflict["chosen"]) != _fold(claim["value"]):
            errors.append(f"{where}.chosen {conflict['chosen']!a} differs from the claim's value "
                          f"{claim['value']!a}")
        distinct = {_fold(observation["value"]) for observation in conflict["observations"]}
        if len(distinct) > 1:
            if "rule" not in conflict:
                errors.append(f"{where}.rule is required when the observations differ")
            if conflict["status"] == "resolved" and not conflict.get("rejected"):
                errors.append(f"{where}.rejected is required when the observations differ and status is resolved")
    return errors


def conflict_summary(manifest: Any) -> str | None:
    """One line counting the manifest's conflicts (and how many are unresolved, with their claims' columns) and
    its uncertainties, for a pull request description. None for a manifest with schema errors."""
    if not isinstance(manifest, dict) or schema_errors(load_schema("evidence-manifest"), manifest):
        return None
    conflicts = [claim for claim in manifest["claims"] if "conflict" in claim]
    unresolved = [claim for claim in conflicts if claim["conflict"]["status"] == "unresolved"]
    columns = sorted({column for claim in unresolved for column in _location_columns(claim)})
    line = f"conflicts: {len(conflicts)} ({len(unresolved)} unresolved"
    line += f": {', '.join(ascii(column) for column in columns)})" if columns else ")"
    return line + f"; uncertainties: {len(manifest.get('uncertainties', []))}"


def _differing_without_conflict(claim: dict[str, Any]) -> bool:
    """Observations that give more than one value (folded) on a claim without a `conflict`."""
    return "conflict" not in claim and len({_fold(o["value"]) for o in claim.get("observations") or []}) > 1


def observation_summary(manifest: Any) -> str | None:
    """One line counting the claims with per-source `observations`, their entries, and the claims without a
    `conflict` whose observations give more than one value (each of these also gets a warning); None when no claim has observations or the manifest has schema errors, so the output
    for manifests without them does not change."""
    if not isinstance(manifest, dict) or schema_errors(load_schema("evidence-manifest"), manifest):
        return None
    observed = [claim for claim in manifest["claims"] if "observations" in claim]
    if not observed:
        return None
    entries = sum(len(claim["observations"]) for claim in observed)
    differing = sum(1 for claim in observed
                    if _differing_without_conflict(claim))
    return (f"observations: {len(observed)} claim(s), {entries} entries; "
            f"{differing} claim(s) with differing values and no conflict")


def _observation_warnings(manifest: Any) -> list[str]:
    """Advisories on claim `observations`: an entry that repeats an earlier one (same source, same value); a claim
    that also has a `conflict`, whose own observations are where each source's value belongs; and observations
    that give more than one value on a claim without a `conflict` (either the sources disagree and the disagreement
    belongs in `conflict`, or they give one value in different words). Returns nothing for a manifest with schema
    errors."""
    if not isinstance(manifest, dict) or schema_errors(load_schema("evidence-manifest"), manifest):
        return []
    warnings: list[str] = []
    for index, claim in enumerate(manifest["claims"]):
        observations = claim.get("observations")
        if not observations:
            continue
        seen: dict[tuple[str, str], int] = {}
        for obs_index, observation in enumerate(observations):
            key = (observation["source_id"], _fold(observation["value"]))
            if key in seen:
                warnings.append(f"claims[{index}].observations[{obs_index}] repeats observations[{seen[key]}]")
            else:
                seen[key] = obs_index
        if "conflict" in claim:
            warnings.append(f"claims[{index}] has both observations and a conflict; "
                            "record what each source says in conflict.observations only")
        elif _differing_without_conflict(claim):
            warnings.append(f"claims[{index}].observations give different values and the claim has no conflict; "
                            "if the sources disagree, record a conflict")
    return warnings


def _location_columns(claim: dict[str, Any]) -> list[str]:
    """The columns a claim is about: scope.column, else every bracketed header and anchor column (source name,
    assay name, technology type) its location names, else the location up to its first comma or 'row(s)'."""
    if isinstance(claim.get("scope"), dict):
        return [claim["scope"]["column"]]
    location = claim["location"]
    named = r"(characteristics|comment|factor value)\s*\[[^\]]*\]|\b(source name|assay name|technology type)\b"
    headers = [m.group(0) for m in re.finditer(named, location, flags=re.IGNORECASE)]
    if headers:
        return headers
    fragment = re.split(r",|\s+rows?\b", location, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    return [fragment or location.strip()]


def _mentions(text: str, column: str) -> bool:
    """Whether text names the column as a whole token, so 'age' is not found in 'storage'."""
    return re.search(rf"(?<![\w\[]){re.escape(column)}(?![\w\]])", text) is not None


def _header(text: str) -> str:
    return re.sub(r"\s*([\[\]])\s*", r"\1", _fold(text))


def _conflict_warnings(manifest: Any) -> list[str]:
    """A conflict rule outside CONFLICT_RULES, a conflict whose observations all agree, and an unresolved
    conflict whose claim carries a value that is neither a reserved word nor flagged in limitations or
    uncertainties. Returns nothing for a manifest with schema errors."""
    if not isinstance(manifest, dict) or schema_errors(load_schema("evidence-manifest"), manifest):
        return []
    warnings: list[str] = []
    flagged = " ".join(_header(text) for text in manifest.get("limitations", []))
    uncertain = {_header(entry["column"]) for entry in manifest.get("uncertainties", []) if isinstance(entry, dict)}
    for index, claim in enumerate(manifest["claims"]):
        conflict = claim.get("conflict")
        if conflict is None:
            continue
        where = f"claims[{index}].conflict"
        rule = conflict.get("rule")
        if rule is not None and rule not in CONFLICT_RULES:
            warnings.append(f"{where}.rule {rule!a} is not one of: {', '.join(CONFLICT_RULES)}")
        if len({_fold(observation["value"]) for observation in conflict["observations"]}) == 1:
            warnings.append(f"{where}: all observations give the same value, so there is no conflict to record")
        if conflict["status"] == "unresolved" and _fold(claim["value"]) not in RESERVED_WORDS:
            columns = [_header(column) for column in _location_columns(claim)]
            unflagged = [c for c in columns if c not in uncertain and not _mentions(flagged, c)]
            if unflagged:
                warnings.append(f"{where} is unresolved, but the claim's value {claim['value']!a} is not a "
                                f"reserved word and {', '.join(unflagged)!a} is not in limitations or uncertainties")
    return warnings


def unavailable_summary(manifest: Any) -> str | None:
    """One line counting the manifest's `unavailable` entries by transience; None when it has none or has schema
    errors, so the output for manifests without them does not change."""
    if not isinstance(manifest, dict) or schema_errors(load_schema("evidence-manifest"), manifest):
        return None
    entries = manifest.get("unavailable") or []
    if not entries:
        return None
    kinds = [transience(entry["reason"]) for entry in entries]
    return (f"unavailable: {len(entries)} source(s); {kinds.count('transient')} transient, "
            f"{kinds.count('permanent')} permanent, {kinds.count('unknown')} unknown")


def _blocker_warnings(manifest: Any) -> list[str]:
    """A `source-inaccessible` blocker with nothing under `unavailable`, so no later run knows what to retry, and an
    entry that repeats an earlier one. Returns nothing for a manifest with schema errors."""
    if not isinstance(manifest, dict) or schema_errors(load_schema("evidence-manifest"), manifest):
        return []
    warnings: list[str] = []
    seen: dict[tuple[str, str], int] = {}
    for index, entry in enumerate(manifest.get("blockers", [])):
        if entry["reason"] == "source-inaccessible" and not manifest.get("unavailable"):
            warnings.append(f"blockers[{index}] is source-inaccessible, but unavailable lists no source")
        key = (entry["reason"], _fold(entry["detail"]))
        if key in seen:
            warnings.append(f"blockers[{index}] repeats blockers[{seen[key]}]")
        seen.setdefault(key, index)
    return warnings


def blocker_summary(manifest: Any) -> str | None:
    """One line naming the manifest's `blockers` reasons; None when it has none or has schema errors."""
    if not isinstance(manifest, dict) or schema_errors(load_schema("evidence-manifest"), manifest):
        return None
    reasons = [entry["reason"] for entry in manifest.get("blockers", [])]
    return f"blockers: {len(reasons)} ({', '.join(reasons)})" if reasons else None


def _unavailable_warnings(manifest: Any) -> list[str]:
    """A `fallback` written as one word that is not a sources[].id (a source used instead belongs in sources, where
    claims can cite it; a URL, DOI or other identifier with ':' or '/' is quiet), an `other` entry with no `note`, and
    an entry that repeats an earlier one (same location and reason). Returns nothing for a manifest with schema
    errors."""
    if not isinstance(manifest, dict) or schema_errors(load_schema("evidence-manifest"), manifest):
        return []
    known = {source["id"] for source in manifest["sources"]}
    warnings: list[str] = []
    seen: dict[tuple[str, str], int] = {}
    for index, entry in enumerate(manifest.get("unavailable", [])):
        fallback = entry.get("fallback")
        word = fallback.strip() if fallback is not None else None
        if word is not None and len(word.split()) == 1 and word not in known and not any(c in word for c in ":/"):
            warnings.append(f"unavailable[{index}].fallback {fallback!a} is not a sources[].id; "
                            "cite the source used instead by its id, or describe it in words")
        if entry["reason"] == "other" and not (entry.get("note") or "").strip():
            warnings.append(f"unavailable[{index}] has reason 'other' and no note; say in note what went wrong")
        key = (entry["location"].strip(), entry["reason"])
        if key in seen:
            warnings.append(f"unavailable[{index}] repeats unavailable[{seen[key]}]")
        else:
            seen[key] = index
    return warnings
