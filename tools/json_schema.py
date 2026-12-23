"""Load and apply the JSON Schemas in tools/schemas/: the evidence manifest, the review report,
the provenance record, the template-completeness report and the QC report.

The review gate runs under a bare ``python3`` from a Claude Code Stop hook, so this module is
stdlib-only. It implements the subset of JSON Schema (draft 2020-12) the bundled schemas use and
refuses any other keyword, so a schema edit cannot add a rule that is silently not enforced.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"
SCHEMAS = {
    "evidence-manifest": SCHEMA_DIR / "evidence-manifest.schema.json",
    "review-report": SCHEMA_DIR / "review-report.schema.json",
    "provenance-record": SCHEMA_DIR / "provenance-record.schema.json",
    "template-completeness": SCHEMA_DIR / "template-completeness.schema.json",
    "qc-report": SCHEMA_DIR / "qc-report.schema.json",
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
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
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
    "raw-file", "biosample", "ontology", "specification", "correction",
)
"""The fixed `sources[].kind` values (skills/sdrf-annotate/references/gather-context.md). Another value is a
warning, not an error, so that manifests written before the list existed stay valid."""


def manifest_warnings(manifest: Any) -> list[str]:
    """Advisories that do not make a manifest invalid: a source kind outside SOURCE_KINDS."""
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
    cite a source id the manifest does not define, locator keys that are not cited sources, and the
    scope rules of `sdrf-tools manifest-scope` (which apply only to claims that have `scope`)."""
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
    return errors + _scope_errors(manifest)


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
