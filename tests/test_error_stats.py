"""Tests for `sdrf-tools provenance errors` (tools/error_stats.py)."""

from __future__ import annotations

import json

import pytest

from tools.cli import main
from tools.error_stats import (
    PERSON,
    UNKNOWN_ORIGIN,
    WHOLE_FILE,
    collect,
    columns_named,
    correction_kind,
    producer_label,
    writer,
)

D = [c * 64 for c in "abcdef"]


def actor(model="model-a", role="producer", kind="agent", name="sdrf-annotate"):
    return {"kind": kind, "name": name, "role": role, **({"model": model} if kind == "agent" else {})}


def finding(location, resolution="open", severity="important", **extra):
    return {"severity": severity, "category": "x", "location": location, "resolution": resolution, **extra}


def value(column, old, new, cells=1, **extra):
    return {"column": column, "from": old, "to": new, "cells": cells,
            **({"runs": ["r.raw"]} if cells else {}), "reason": {"note": "checked"}, **extra}


def record(*steps):
    """steps: (step, actor, extra); a changing step moves to the next digest."""
    entries, at = [], 0
    for i, (step, who, extra) in enumerate(steps):
        before = None if step == "annotate" else D[at]
        if step in ("revise", "manual-edit", "bulk-update"):
            at += 1
            values = extra.pop("values", None)
            columns = extra.pop("columns", None) or list(dict.fromkeys(v["column"] for v in values))
            extra["changes"] = {"columns": columns, "cells_changed": sum(v["cells"] for v in values) if values else 1,
                                **({"values": values} if values else {})}
        if step == "review":
            extra = {"review": {"verdict": extra.pop("verdict", "FAIL"), "independent": True,
                                "findings": extra.pop("findings", [])}, **extra}
        entries.append({"index": i, "step": step, "recorded_at": f"2026-12-21T10:00:{i:02d}Z", "actor": who,
                        "sha256_before": before, "sha256_after": D[at],
                        **({"entry_version": 2} if "changes" in extra and "values" in extra["changes"] else {}), **extra})
    return {"schema_version": 4, "dataset": "PXD000001", "artifact": "PXD000001.sdrf.tsv", "entries": entries}


REVIEWER = actor("model-r", "reviewer", name="sdrf-adversarial-review")


def write(tmp_path, name, *steps):
    path = tmp_path / f"{name}.provenance.json"
    path.write_text(json.dumps(record(*steps)), encoding="utf-8")
    return path


def test_columns_named_normalises_and_dedupes():
    assert columns_named("Comment[Instrument], rows 1-3; comment [instrument]; factor value[time]; Source Name") == [
        "comment[instrument]", "factor value[time]", "source name"]
    assert columns_named("PXD1.evidence.json, limitations[7]") == []


@pytest.mark.parametrize("group, kind", [
    ({"header": True, "from": None, "to": "comment[label]"}, "column added"),
    ({"header": True, "from": "comment[label]", "to": None}, "column removed"),
    ({"header": True, "from": "Comment[label]", "to": "comment[label]"}, "column renamed"),
    ({"from": None, "to": "1"}, None),
    ({"from": "1", "to": None}, None),
    ({"from": "Not Available", "to": "male"}, "filled"),
    ({"from": "male", "to": "not available"}, "withdrawn"),
    ({"from": "male", "to": "female"}, "replaced"),
    ({"from": "not available", "to": "not applicable"}, "replaced"),
])
def test_correction_kind(group, kind):
    assert correction_kind(group) == kind


def test_producer_label():
    assert producer_label({"step": "annotate", "actor": actor()}) == "model-a"
    assert producer_label({"step": "annotate", "actor": actor("unknown")}) == "sdrf-annotate (model not recorded)"
    assert producer_label({"step": "import", "actor": actor()}) == UNKNOWN_ORIGIN
    assert producer_label({"step": "manual-edit", "actor": actor(kind="human", name="Jane Doe")}) == PERSON
    assert producer_label({"step": "stamp", "actor": actor(kind="pipeline", name="stamper")}) == "stamper"


def test_an_error_belongs_to_the_last_writer_of_the_column():
    entries = record(
        ("annotate", actor("model-a"), {}),
        ("review", REVIEWER, {"findings": [finding("comment[instrument]")]}),
        ("revise", actor("model-b"), {"values": [value("comment[instrument]", "x", "y")]}),
        ("review", REVIEWER, {}),
    )["entries"]
    assert writer(entries, 1, "comment[instrument]")["actor"]["model"] == "model-a"
    assert writer(entries, 3, "comment[instrument]")["actor"]["model"] == "model-b"
    assert writer(entries, 3, "comment[label]")["actor"]["model"] == "model-a"  # model-b never wrote it
    assert writer(entries, 3, None)["actor"]["model"] == "model-b"


def test_findings_count_as_errors_only_when_acted_on(tmp_path):
    write(tmp_path, "one",
          ("annotate", actor(), {}),
          ("review", REVIEWER, {"findings": [
              finding("comment[instrument] rows 1-3", error_class="weaker-source"),
              finding("characteristics[sex]", severity="minor"),
              finding("characteristics[age]", severity="minor"),
              finding("comment[label]", severity="minor"),
              finding("PXD1.evidence.json"),
              finding("characteristics[disease]"),
          ]}),
          ("revise", actor("model-b"), {
              "values": [value("comment[instrument]", "x", "y"), value("characteristics[age]", "1Y", "2Y")],
              "addresses": [{"entry": 1, "finding": 0, "resolution": "fixed"}, {"entry": 1, "finding": 1},
                            {"entry": 1, "finding": 4, "resolution": "set-not-available"},
                            {"entry": 1, "finding": 5, "resolution": "rejected"}]}))
    stats = collect([tmp_path])
    assert not stats.invalid
    a = stats.models["model-a"].to_dict()
    assert a["findings"] == {"confirmed": 2, "acted-on": 1, "column-changed": 1, "reported": 1, "rejected": 1}
    assert a["error_findings"] == 3
    assert a["error_findings_by_severity"] == {"important": 2, "minor": 1}
    assert a["error_findings_by_class"] == {"unclassified": 2, "weaker-source": 1}
    assert a["files_with_error_finding_by_column"] == {
        WHOLE_FILE: 1, "characteristics[sex]": 1, "comment[instrument]": 1}
    assert a["first_review"] == {"model-r": {"FAIL": 1}}
    assert "model-b" not in stats.models  # it corrected values, nobody corrected it


def test_a_finding_on_several_columns_counts_once_per_model(tmp_path):
    write(tmp_path, "one",
          ("annotate", actor(), {}),
          ("review", REVIEWER, {"findings": [finding("comment[label]; characteristics[sex]", "fixed")]}))
    a = collect([tmp_path]).models["model-a"]
    assert a.errors == 1
    assert set(a.finding_columns) == {"comment[label]", "characteristics[sex]"}


def test_corrections_count_files_not_cells(tmp_path):
    fix = [value("comment[instrument]", "LTQ", "LTQ XL", cells=900), value("characteristics[sex]", "not available", "male"),
           value("comment[label]", None, "comment[label]", cells=0, header=True),
           value("comment[label]", None, "label free sample", cells=3)]
    for name in ("one", "two"):
        write(tmp_path, name, ("annotate", actor(), {}), ("review", REVIEWER, {}),
              ("revise", actor("model-b"), {"values": [dict(v) for v in fix]}))
    write(tmp_path, "old", ("annotate", actor(), {}), ("review", REVIEWER, {}),
          ("revise", actor("model-b"), {"columns": ["Comment[Instrument]"]}))
    a = collect([tmp_path]).models["model-a"].to_dict()
    assert a["files_corrected_by_column"] == {
        "comment[instrument]": {"files": 3, "replaced": 2, "not recorded": 1},
        "characteristics[sex]": {"files": 2, "filled": 2},
        "comment[label]": {"files": 2, "column added": 2}}
    assert a["corrected_values"][1] == {"column": "comment[instrument]", "from": "LTQ", "to": "LTQ XL", "files": 2}


def test_a_bulk_update_is_no_error_of_the_producer(tmp_path):
    write(tmp_path, "one", ("annotate", actor(), {}), ("review", REVIEWER, {"verdict": "PASS"}),
          ("bulk-update", actor(kind="pipeline", name="orgpart"), {
              "values": [value("characteristics[organism part]", "cell culture", "blood")]}))
    a = collect([tmp_path]).models["model-a"].to_dict()
    assert a["files_corrected_by_column"] == {} and a["files_bulk_updated"] == 1


def test_an_imported_file_has_no_known_author(tmp_path):
    write(tmp_path, "one", ("import", actor("unknown", "maintainer"), {}),
          ("review", REVIEWER, {"findings": [finding("characteristics[disease]", "fixed")]}))
    path = tmp_path / "one.provenance.json"
    doc = json.loads(path.read_text())
    doc["entries"][0]["sha256_before"] = None
    path.write_text(json.dumps(doc))
    stats = collect([path])
    assert not stats.invalid and stats.models[UNKNOWN_ORIGIN].errors == 1


def test_cli_text_json_filter_and_exit_codes(tmp_path, capsys, monkeypatch):
    def run(*argv):
        monkeypatch.setattr("sys.argv", ["sdrf-tools", *map(str, argv)])
        with pytest.raises(SystemExit) as exit_info:
            main()
        return exit_info.value.code

    write(tmp_path, "one", ("annotate", actor(), {}),
          ("review", REVIEWER, {"findings": [finding("comment[instrument]", "fixed")]}),
          ("revise", actor("model-b"), {"values": [value("comment[instrument]", "LTQ", "LTQ XL")]}))
    assert run("provenance", "errors", tmp_path) == 0
    out = capsys.readouterr().out
    assert "model-a; model-r" in out and "comment[instrument]: LTQ -> LTQ XL" in out
    assert run("provenance", "errors", tmp_path, "--json", "--model", "MODEL-A") == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["records"] == 1 and [m["model"] for m in doc["models"]] == ["model-a"]
    (tmp_path / "bad.provenance.json").write_text("{}")
    assert run("provenance", "errors", tmp_path) == 1
    assert "not counted" in capsys.readouterr().out
    empty = tmp_path / "empty"
    empty.mkdir()
    assert run("provenance", "errors", empty) == 1
