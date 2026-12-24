"""Tests for `sdrf-tools provenance errors` (tools/error_stats.py)."""

from __future__ import annotations

import json

import pytest

from tools.cli import main
from tools.error_stats import (
    PERSON,
    PHASES,
    ROWS,
    UNKNOWN_ORIGIN,
    WHOLE_FILE,
    collect,
    columns_named,
    corrections,
    producer_label,
    writer,
)

D = [c * 64 for c in "abcdef"]
BEFORE, AFTER = PHASES
CHANGING = ("revise", "manual-edit", "bulk-update")


def actor(model="model-a", role="producer", kind="agent", name="sdrf-annotate"):
    return {"kind": kind, "name": name, "role": role, **({"model": model} if kind == "agent" else {})}


REVIEWER = actor("model-r", "reviewer", name="sdrf-adversarial-review")
B = actor("model-b")


def finding(location, resolution="open", severity="important", **extra):
    return {"severity": severity, "category": "x", "location": location, "resolution": resolution, **extra}


def value(column, old, new, cells=1, **extra):
    return {"column": column, "from": old, "to": new, "cells": cells, "reason": {"note": "checked"}, **extra}


def header(column, old, new, **extra):
    return value(column, old, new, cells=0, header=True, **extra)


def changed(*values, columns=None, **extra):
    """The fields of a changing entry; without values, one that only names its columns."""
    names = columns or list(dict.fromkeys(v["column"] for v in values))
    cells = sum(v["cells"] for v in values) or 1
    return {"changes": {"columns": names, "cells_changed": cells, **({"values": list(values)} if values else {})}, **extra}


def review(*findings, verdict="FAIL"):
    return {"review": {"verdict": verdict, "independent": True, "findings": list(findings)}}


def record(*steps, start=None):
    """steps: (step, actor, fields). A changing step moves to the next digest; `start`: the digest before entry 0."""
    entries, at, versioned = [], 0, False
    for i, (step, who, fields) in enumerate(steps):
        before = start if i == 0 and step in ("annotate", "import") else D[at]
        at += step in CHANGING
        versioned |= "values" in fields.get("changes", {})
        entries.append({"index": i, "step": step, "recorded_at": f"2026-12-21T10:00:{i:02d}Z", "actor": who,
                        "sha256_before": before, "sha256_after": D[at],
                        **({"entry_version": 2} if versioned else {}), **fields})
    return {"schema_version": 4, "dataset": "PXD000001", "artifact": "PXD000001.sdrf.tsv", "entries": entries}


@pytest.fixture
def stats_of(tmp_path):
    def run(*records):
        for n, doc in enumerate(records):
            (tmp_path / f"r{n}.provenance.json").write_text(json.dumps(doc), encoding="utf-8")
        stats = collect([tmp_path])
        assert not stats.invalid, stats.invalid
        return stats
    return run


def test_columns_named_normalises_dedupes_and_skips_placeholders():
    assert columns_named("Comment[Instrument], rows 1-3; comment [instrument]; factor value[time]; Source Name") == [
        "comment[instrument]", "factor value[time]", "source name"]
    assert columns_named("PXD1.evidence.json, limitations[7]") == []
    assert columns_named("evidence/summary.txt") == []
    assert columns_named("factor value[...], characteristics[organism|disease]") == []


def test_producer_label():
    assert producer_label({"step": "annotate", "actor": actor()}) == "model-a"
    assert producer_label({"step": "annotate", "actor": actor("Grok 4.7")}) == "grok-4.7"
    assert producer_label({"step": "annotate", "actor": actor("unknown")}) == "sdrf-annotate (model not recorded)"
    assert producer_label({"step": "import", "actor": actor()}) == producer_label(None) == UNKNOWN_ORIGIN
    assert producer_label({"step": "manual-edit", "actor": actor(kind="human", name="Jane Doe")}) == PERSON
    assert producer_label({"step": "stamp", "actor": actor(kind="pipeline", name="stamper")}) == "stamper"


# --- who wrote the column ---------------------------------------------------------------------------

def test_an_error_belongs_to_the_last_writer_of_the_column():
    entries = record(("annotate", actor(), {}), ("review", REVIEWER, review()),
                     ("revise", B, changed(value("comment[instrument]", "x", "y"))), ("review", REVIEWER, review()))["entries"]
    assert writer(entries, 1, "comment[instrument]")["actor"] == actor()
    assert writer(entries, 3, "comment[instrument]")["actor"] == B
    assert writer(entries, 3, "comment[label]")["actor"] == actor()  # model-b never wrote it
    assert writer(entries, 3, None)["actor"] == B


def test_a_stamp_writes_its_columns():
    stamper = actor(kind="pipeline", name="stamper")
    entries = record(("annotate", actor(), {}), ("stamp", stamper, changed(columns=["source name"])),
                     ("review", REVIEWER, review()))["entries"]
    assert writer(entries, 2, "source name")["actor"] == stamper
    assert writer(entries, 2, "comment[label]")["actor"] == writer(entries, 2, None)["actor"] == actor()


def test_an_annotate_that_changes_nothing_or_lists_its_columns_does_not_take_over_the_file():
    entries = record(("annotate", actor(), {}), ("annotate", B, {}), ("review", REVIEWER, review()))["entries"]
    assert writer(entries, 2, "comment[label]")["actor"] == actor()
    entries[1].update(sha256_after=D[1], **changed(columns=["comment[label]"]))
    assert writer(entries, 2, "comment[label]")["actor"] == B
    assert writer(entries, 2, "characteristics[sex]")["actor"] == actor()


def test_a_first_entry_that_corrects_a_published_file_is_not_blamed_for_it(stats_of):
    person = actor(kind="human", name="Jane Doe", role="maintainer")
    stats = stats_of(record(("manual-edit", person, changed(value("characteristics[cell type]", "epithelial", "epithelial cell")))))
    assert set(stats.models) == {UNKNOWN_ORIGIN}
    origin = stats.models[UNKNOWN_ORIGIN].to_dict()
    assert origin["files"] == 1 and origin["files_with_an_error"] == {BEFORE: 1, AFTER: 0}
    assert origin["files_with_an_error_share"] == {BEFORE: None, AFTER: None}  # only corrected files have such a record


def test_a_first_annotate_of_a_published_file_has_no_known_author_either(stats_of):
    stats = stats_of(record(("annotate", actor(), {}), ("review", REVIEWER, review(finding("characteristics[sex]", "fixed"))),
                            start=D[1]))
    assert stats.models[UNKNOWN_ORIGIN].files and "model-a" not in stats.models


def test_an_imported_file_has_no_known_author(stats_of):
    stats = stats_of(record(("import", actor("unknown", "maintainer"), {}),
                            ("review", REVIEWER, review(finding("characteristics[disease]", "fixed"))), start=D[0]))
    origin = stats.models[UNKNOWN_ORIGIN].to_dict()
    assert origin["files_with_an_error"][BEFORE] == 1 and origin["first_review"] == {}


# --- findings ---------------------------------------------------------------------------------------

def test_a_finding_is_an_error_when_it_led_to_a_change(stats_of):
    stats = stats_of(record(
        ("annotate", actor(), {}),
        ("review", REVIEWER, review(
            finding("comment[instrument] rows 1-3", error_class="weaker-source"),
            finding("rows whose comment[data file] is x.raw: characteristics[sex]", severity="minor"),
            finding("characteristics[age]"), finding("comment[label]"), finding("rows 3-9"),
            finding("characteristics[disease]"), finding("comment[fraction identifier]"))),
        ("revise", B, changed(
            value("comment[instrument]", "x", "y"), value("characteristics[age]", "1Y", "2Y"),
            value("characteristics[sex]", "male", "female"),
            addresses=[{"entry": 1, "finding": 0, "resolution": "fixed"}, {"entry": 1, "finding": 1},
                       {"entry": 1, "finding": 4}, {"entry": 1, "finding": 5, "resolution": "rejected"},
                       {"entry": 1, "finding": 6}]))))
    a = stats.models["model-a"].to_dict()
    assert a["findings"] == {"fixed": 1, "corrected": 1, "addressed": 2, "column-changed": 1, "reported": 1, "rejected": 1}
    assert a["error_findings_by_severity"] == {"important": 1, "minor": 1}
    assert a["error_findings_by_class"] == {"unclassified": 1, "weaker-source": 1}
    # comment[data file] only says which rows are meant
    assert a["files_with_an_error_finding_by_column"] == {"characteristics[sex]": 1, "comment[instrument]": 1}
    assert a["first_review"] == {"model-r": {"FAIL": 1}}
    assert "model-b" not in stats.models  # it corrected values, nobody corrected it


def test_a_fixed_finding_without_a_column_counts_for_the_whole_file(stats_of):
    a = stats_of(record(("annotate", actor(), {}), ("review", REVIEWER, review(
        finding("rows 3-9 of evidence/summary.txt are missing", "fixed")))))
    assert a.models["model-a"].to_dict()["files_with_an_error_finding_by_column"] == {WHOLE_FILE: 1}


def test_a_finding_on_the_record_is_no_error_of_the_sdrf(stats_of):
    stats = stats_of(record(
        ("annotate", actor(), {}),
        ("review", REVIEWER, review(finding("comment[label]", "fixed", error_class="record"),
                                    finding("evidence manifest claim c1", "fixed"), finding("comment[instrument]"))),
        # the manifest was repaired, the SDRF is the same
        ("review", REVIEWER, review(verdict="PASS") | {"addresses": [{"entry": 1, "finding": 2, "resolution": "fixed"}]})))
    a = stats.models["model-a"].to_dict()
    assert a["files_with_an_error"] == {BEFORE: 0, AFTER: 0} and a["findings"] == {} and a["record_findings"] == 3
    assert "on the manifest or record: 3" in stats.render()


def test_draft_repairs_and_errors_that_passed_a_review_are_counted_apart(stats_of):
    fix = changed(value("comment[label]", "x", "y"))
    draft = record(("annotate", actor(), {}), ("review", REVIEWER, review()), ("revise", B, fix),
                   ("review", REVIEWER, review(verdict="PASS")))
    late = record(("annotate", actor(), {}), ("review", REVIEWER, review(verdict="PASS")),
                  ("review", REVIEWER, review(finding("comment[label]"))),
                  ("revise", B, {**fix, "addresses": [{"entry": 2, "finding": 0, "resolution": "fixed"}]}))
    stats = stats_of(draft, late, late)
    a = stats.models["model-a"].to_dict()
    assert a["files_with_an_error"] == {BEFORE: 1, AFTER: 2}
    assert a["files_with_an_error_share"] == {BEFORE: 0.3333, AFTER: 0.6667}
    assert a["files_corrected_by_column"]["comment[label]"] == {"files": 3, AFTER: 2, "kinds": {"replaced": 3}}
    assert a["files_looked_at_again_after_a_pass"] == 2 and "2 of 2" in stats.render()


def test_a_bulk_update_and_its_review_are_no_second_look(stats_of):
    pipeline = actor(kind="pipeline", name="orgpart")
    passed = [("annotate", actor(), {}), ("review", REVIEWER, review(verdict="PASS"))]
    bulk = changed(value("characteristics[organism part]", "cell culture", "blood"))
    stats = stats_of(record(*passed), record(*passed, ("bulk-update", pipeline, bulk), ("review", REVIEWER, review(verdict="PASS"))),
                     record(*passed, ("review", REVIEWER, review(verdict="PASS"))))
    assert stats.models["model-a"].to_dict()["files_looked_at_again_after_a_pass"] == 1


def test_every_file_corrected_after_a_pass_was_looked_at_again(stats_of):
    pipeline = actor(kind="pipeline", name="fixer")
    passed = [("annotate", actor(), {}), ("review", REVIEWER, review(verdict="PASS"))]
    fix = changed(value("comment[label]", "x", "y"))
    found = [("annotate", actor(), {}), ("review", REVIEWER, review(finding("comment[label]"), verdict="PASS"))]
    stats = stats_of(
        record(*passed, ("revise", pipeline, fix)), record(*passed, ("manual-edit", pipeline, fix)),
        record(*passed, ("review", pipeline, review(finding("comment[label]", "fixed")))),
        record(*found, ("bulk-update", pipeline, {**fix, "addresses": [{"entry": 1, "finding": 0, "resolution": "fixed"}]})),
        record(*passed, ("review", pipeline, review(verdict="PASS"))))
    a = stats.models["model-a"].to_dict()
    assert a["files_with_an_error"][AFTER] == a["files_looked_at_again_after_a_pass"] == 4


def test_a_pipeline_correction_of_another_models_column_is_a_second_look_too(stats_of):
    fix, again = (changed(value("comment[label]", *v)) for v in (("x", "y"), ("y", "z")))
    a = stats_of(record(("annotate", actor(), {}), ("review", REVIEWER, review()), ("revise", B, fix),
                        ("review", REVIEWER, review(verdict="PASS")),
                        ("revise", actor(kind="pipeline", name="fixer"), again))).models["model-a"].to_dict()
    assert a["files_with_an_error"] == {BEFORE: 1, AFTER: 0} and a["files_looked_at_again_after_a_pass"] == 1


def test_resolved_in_names_the_entry_that_fixed_a_finding(stats_of):
    """Another way than `addresses` to say it: the phase and the unchanged SDRF follow the fixing entry."""
    fix = changed(value("comment[label]", "x", "y"))
    late = record(("annotate", actor(), {}), ("review", REVIEWER, review(
        finding("comment[label]", "fixed", resolved_in=2), verdict="PASS")), ("revise", B, fix))
    same = record(("annotate", actor(), {}), ("review", REVIEWER, review(finding("comment[label]", "fixed", resolved_in=2))),
                  ("review", REVIEWER, review(verdict="PASS")))
    both = record(("annotate", actor(), {}), ("review", REVIEWER, review(
        finding("comment[label]", "open", resolved_in=3), verdict="PASS")),
        ("review", REVIEWER, review(verdict="PASS") | {"addresses": [{"entry": 1, "finding": 0, "resolution": "fixed"}]}),
        ("revise", B, changed(value("comment[instrument]", "x", "y"))))
    a = stats_of(late, same, both).models["model-a"].to_dict()
    assert a["files_with_an_error"] == {BEFORE: 0, AFTER: 2}
    assert a["findings"] == {"fixed": 1} and a["record_findings"] == 2


def test_an_address_after_resolved_in_does_not_move_the_fix(stats_of):
    stats = stats_of(record(
        ("annotate", actor(), {}), ("review", REVIEWER, review(finding("comment[label]", "fixed", resolved_in=2))),
        ("revise", B, changed(value("comment[label]", "x", "y"))), ("review", REVIEWER, review(verdict="PASS")),
        ("review", REVIEWER, review(verdict="PASS") | {"addresses": [{"entry": 1, "finding": 0, "resolution": "fixed"}]})))
    a = stats.models["model-a"].to_dict()
    assert a["files_with_an_error"] == {BEFORE: 1, AFTER: 0} and a["findings"] == {"fixed": 1}


def test_an_error_in_a_file_another_model_started_stays_out_of_the_share(stats_of):
    stats = stats_of(record(
        ("annotate", actor(), {}), ("review", REVIEWER, review()),
        ("revise", B, changed(value("comment[label]", "x", "y"))),
        ("review", REVIEWER, review(finding("comment[label]"))),
        ("revise", actor(), changed(value("comment[label]", "y", "z"),
                                    addresses=[{"entry": 3, "finding": 0, "resolution": "fixed"}]))))
    b = stats.models["model-b"].to_dict()
    assert b["files"] == 0 and set(b["files_with_an_error"].values()) == {0}
    assert set(b["files_with_an_error_share"].values()) == {None}
    assert b["files_with_an_error_started_by_others"] == 1
    assert "model-b" in stats.render()


def test_a_failed_review_without_findings_is_flagged(stats_of):
    stats = stats_of(record(("annotate", actor(), {}), ("review", REVIEWER, review())))
    assert stats.models["model-a"].to_dict()["files_failed_without_findings"] == 1
    assert "1 of 1*" in stats.render()


# --- corrections ------------------------------------------------------------------------------------

@pytest.mark.parametrize("group, kind", [
    (header("comment[label]", None, "comment[label]"), "column added"),
    (header("comment[label]", "comment[label]", None), "column removed"),
    (header("comment[label]", "Comment[label]", "comment[label]"), "column renamed"),
    (value("characteristics[sex]", "Not Available", "male"), "filled"),
    (value("characteristics[sex]", "male", "not available"), "withdrawn"),
    (value("characteristics[sex]", "male", "female"), "replaced"),
    (value("characteristics[sex]", "not available", "not applicable"), "replaced"),
])
def test_the_kind_of_a_correction(group, kind):
    kinds, _ = corrections(changed(group))
    assert kinds == {group["column"]: {kind}}


def test_the_cells_of_a_new_column_count_with_its_header_and_new_rows_apart():
    kinds, pairs = corrections(changed(header("comment[label]", None, "comment[label]"), value("comment[label]", None, "x"),
                                       value("source name", None, "S9"), value("comment[data file]", None, "r9.raw")))
    assert kinds == {"comment[label]": {"column added"}, ROWS: {"rows added"}} and pairs == {}


def test_a_modification_inserted_before_another_is_one_added_value():
    mod = "comment[modification parameters]"
    kinds, pairs = corrections(changed(
        value(mod, "NT=Oxidation", "NT=Acetyl", cells=5, occurrence=1),
        header(mod, None, mod, occurrence=2), value(mod, None, "NT=Oxidation", cells=5, occurrence=2)))
    assert kinds == {mod: {"value added"}} and pairs == {mod: {(None, "NT=Acetyl")}}
    # the same values in another order are no correction
    assert corrections(changed(value(mod, "a", "b", occurrence=0), value(mod, "b", "a", occurrence=1)))[0] == {}


def test_left_out_values_still_name_their_column():
    entry = changed(value("source name", "a", "b"), columns=["source name", "characteristics[age]"])
    entry["changes"]["omitted"] = [{"column": "characteristics[age]", "groups": 30, "cells": 30},
                                   {"column": "source name", "groups": 3, "cells": 3}]
    assert corrections(entry)[0] == {"source name": {"replaced"}, "characteristics[age]": {"not recorded"}}


def test_left_out_values_of_added_rows_and_of_repeated_columns():
    mod = "comment[modification parameters]"
    rows = changed(value("source name", "S9", None), columns=["source name", "characteristics[age]"])
    rows["changes"]["omitted"] = [{"column": "characteristics[age]", "groups": 30, "cells": 30}]
    assert corrections(rows)[0] == {ROWS: {"rows removed"}}  # the left-out cells are the removed rows
    # a shifted partner that was left out must not look like a replacement
    entry = changed(value(mod, "NT=Oxidation", "NT=Acetyl", occurrence=1), header(mod, None, mod, occurrence=2))
    entry["changes"]["omitted"] = [{"column": mod, "occurrence": 2, "groups": 1, "cells": 1}]
    assert corrections(entry) == ({mod: {"not recorded"}}, {})
    entry["changes"]["values"].append(value("source name", None, "S9"))
    assert corrections(entry)[0] == {mod: {"not recorded"}, ROWS: {"rows added"}}


def test_a_finding_is_not_corrected_by_added_rows(stats_of):
    a = stats_of(record(("annotate", actor(), {}), ("review", REVIEWER, review(finding("characteristics[sex]"))),
                        ("revise", B, changed(value("source name", None, "S9"), value("characteristics[sex]", None, "male"),
                                              addresses=[{"entry": 1, "finding": 0}])))).models["model-a"].to_dict()
    assert a["findings"] == {"addressed": 1}


def test_corrections_count_files_not_cells(stats_of):
    fix = [value("comment[instrument]", "LTQ", "LTQ XL", cells=900), value("characteristics[sex]", "not available", "male")]
    new = [("annotate", actor(), {}), ("review", REVIEWER, review()), ("revise", B, changed(*fix))]
    old = [*new[:2], ("revise", B, changed(columns=["Comment[Instrument]"]))]
    a = stats_of(record(*new), record(*new), record(*old)).models["model-a"].to_dict()
    assert a["files_corrected_by_column"] == {
        "comment[instrument]": {"files": 3, AFTER: 0, "kinds": {"replaced": 2, "not recorded": 1}},
        "characteristics[sex]": {"files": 2, AFTER: 0, "kinds": {"filled": 2}}}
    assert {"column": "comment[instrument]", "from": "LTQ", "to": "LTQ XL", "files": 2} in a["corrected_values"]
    assert a["files_with_an_error_share"][BEFORE] == 1.0


def test_a_bulk_update_is_no_error_of_the_producer(stats_of):
    a = stats_of(record(("annotate", actor(), {}), ("review", REVIEWER, review(verdict="PASS")),
                        ("bulk-update", actor(kind="pipeline", name="orgpart"),
                         changed(value("characteristics[organism part]", "cell culture", "blood"))))).models["model-a"].to_dict()
    assert a["files_with_an_error"] == {BEFORE: 0, AFTER: 0} and a["files_bulk_updated"] == 1


# --- command line -----------------------------------------------------------------------------------

def test_cli(tmp_path, capsys, monkeypatch):
    def run(*argv):
        monkeypatch.setattr("sys.argv", ["sdrf-tools", "provenance", "errors", *map(str, argv)])
        with pytest.raises(SystemExit) as exit_info:
            main()
        out = capsys.readouterr()
        return exit_info.value.code, out.out + out.err

    path = tmp_path / "one.provenance.json"
    path.write_text(json.dumps(record(
        ("annotate", actor(), {}), ("review", REVIEWER, review(finding("comment[instrument]", "fixed"))),
        ("revise", B, changed(value("comment[instrument]", "LTQ", "LTQ XL"))))))
    code, out = run(tmp_path)
    assert code == 0 and "model-a; model-r" in out and "comment[instrument]: LTQ -> LTQ XL" in out
    code, out = run(tmp_path, path, "--json", "--model", "MODEL-A")  # given twice, counted once
    doc = json.loads(out)
    assert doc["records"] == 1 and [(m["model"], m["files"]) for m in doc["models"]] == [("model-a", 1)]
    assert "No model matches" in run(tmp_path, "--model", "nobody")[1]
    named = record(("annotate", actor("unknown", name="Codex run"), {}), ("review", REVIEWER, review()))
    (tmp_path / "two.provenance.json").write_text(json.dumps(named))
    assert "Codex run (model not recorded)" in run(tmp_path, "--model", "codex")[1]
    assert run(tmp_path, "--top", "-1")[0] == 2
    (tmp_path / "bad.provenance.json").write_text("{}")
    code, out = run(tmp_path)
    assert code == 1 and "not counted" in out
    empty = tmp_path / "empty"
    empty.mkdir()
    code, out = run(empty)
    assert code == 1 and "no *.provenance.json found" in out
