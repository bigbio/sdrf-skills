"""Tests for tools.channel_evidence - no network."""

from __future__ import annotations

import io
import json
import zipfile
from unittest.mock import MagicMock

import pytest

from tools import channel_evidence as ce


def _zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def _resp(status=200, content=b""):
    r = MagicMock()
    r.status_code, r.content = status, content
    r.iter_content.return_value = iter([content])
    return r


def test_excerpts_keeps_channel_lines_with_context_and_tags_the_source():
    sources = {"paper": "intro\n" * 20 + "TMT 126 was the control\n" + "outro\n" * 20}
    text = ce.excerpts(sources)
    assert text.startswith("[paper]") and "TMT 126 was the control" in text
    assert text.count("intro") <= ce.WINDOW and text.count("outro") <= ce.WINDOW


def test_excerpts_skips_a_source_without_any_channel_word():
    assert ce.excerpts({"paper": "nothing relevant here\njust prose\n"}) == ""


def test_excerpts_puts_tables_before_prose():
    text = ce.excerpts({"paper": "TMT labelled\n", "deposit/m.xml": "experiment\n", "supp/t.txt": "channel\tsample\n1\tliver\n"})
    assert text.index("[supp/t.txt]") < text.index("[deposit/m.xml]") < text.index("[paper]")


def test_a_long_deposit_file_cannot_crowd_out_the_supplement():
    big = "\n".join(f"experiment line {i}" for i in range(20000))
    text = ce.excerpts({"deposit/mqpar.xml": big, "supp/t.txt": "channel\tsample\n1\tliver\n"})
    assert "1\tliver" in text and text.count("experiment line") < 600


def test_verify_keeps_an_entry_whose_quote_is_in_its_source():
    src = {"paper": "Replicate WT 1 was labelled with 126, KO 1 with 127N"}
    ans = {"map": [{"channel": "TMT126", "sample": "WT 1", "source": "paper",
                    "quote": "WT 1 was labelled  with 126"}]}
    out = ce.verify(ans, src)
    assert len(out["map"]) == 1 and out["dropped"] == []


def test_verify_drops_a_quote_that_is_not_in_the_named_source_or_names_no_source():
    src = {"paper": "labelled with 126, 127N"}
    ans = {"map": [{"channel": "TMT131", "source": "paper", "quote": "pooled sample in 131"},
                   {"channel": "TMT126", "source": "supp/x.txt", "quote": "labelled with 126"},
                   {"channel": "TMT127N", "source": "paper", "quote": "126"}]}
    out = ce.verify(ans, src)
    assert out["map"] == [] and len(out["dropped"]) == 3  # absent, unknown source, quote too short to prove anything


def test_gather_collects_record_paper_supplement_and_design_files():
    evidence = {"pride.json": "{}", "manuscript.txt": "paper text PMC1234567",
                "files.json": json.dumps({"other_files": ["mqpar.xml", "proteinGroups.txt", "x.sdrf.tsv"],
                                          "urls": {"mqpar.xml": "https://h/mqpar.xml",
                                                   "proteinGroups.txt": "https://h/pg.txt",
                                                   "x.sdrf.tsv": "https://h/x"}})}
    pages = {f"{ce.EPMC}/PMC1234567/supplementaryFiles": _resp(content=_zip({"a_si_002.txt": "Experiments\tChannels\n",
                                                                             "fig.gif": "x"})),
             "https://h/mqpar.xml": _resp(content=b"<experiments>DDA_1</experiments>")}
    out = ce.gather("PXD1", get=lambda url: pages.get(url, _resp(404)), fetch=lambda acc: evidence)
    assert set(out) == {"record", "paper", "supp/a_si_002.txt", "deposit/mqpar.xml"}
    assert "DDA_1" in out["deposit/mqpar.xml"]


def test_gather_without_a_pmcid_makes_no_supplement_request():
    seen = []
    ce.gather("PXD1", get=lambda url: seen.append(url) or _resp(404),
              fetch=lambda acc: {"pride.json": "{}", "manuscript.txt": "no id here"})
    assert seen == []


def test_ask_returns_the_json_object_of_the_reply():
    post = MagicMock()
    post.return_value.json.return_value = {"choices": [{"message": {"content": 'Here: {"plex": "TMT10plex", "map": []}'}}]}
    assert ce.ask("q", "m", "k", "https://gateway.example.org/v1", post=post)["plex"] == "TMT10plex"
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer k"


def test_ask_refuses_a_reply_without_json():
    post = MagicMock()
    post.return_value.json.return_value = {"choices": [{"message": {"content": "I cannot tell"}}]}
    with pytest.raises(ValueError):
        ce.ask("q", "m", "k", "https://gateway.example.org/v1", post=post)


def test_a_short_supplementary_table_is_kept_whole_even_when_most_rows_name_no_channel_word():
    table = "Experiments\tChannels\tSamples\n" + "".join(f"IDA_1\t{i}\tKidney{i}\n" for i in range(1, 9))
    text = ce.excerpts({"supp/t.txt": table})
    assert all(f"Kidney{i}" in text for i in range(1, 9))


SRC = {"paper": "TMT 126 was the control and 127N the treated sample", "record": "{}"}


def test_run_with_an_answer_file_writes_the_verified_map_and_the_bundle(tmp_path, capsys):
    ans = tmp_path / "a.json"
    ans.write_text(json.dumps({"map": [{"channel": "TMT126", "sample": "control", "source": "paper",
                                        "quote": "126 was the control"},
                                       {"channel": "TMT131", "sample": "x", "source": "paper", "quote": "invented text"}]}))
    assert ce.run("PXD1", tmp_path / "o", answer=ans, sources=SRC) == 0
    checked = json.loads((tmp_path / "o" / "channel_map.json").read_text())
    assert [e["channel"] for e in checked["map"]] == ["TMT126"] and len(checked["dropped"]) == 1
    assert "SOURCES" in (tmp_path / "o" / "channel_bundle.txt").read_text()
    assert (tmp_path / "o" / "channel_sources" / "paper.txt").exists()


def test_run_without_a_model_or_answer_only_writes_the_bundle(tmp_path):
    assert ce.run("PXD1", tmp_path / "o", sources=SRC) == 0
    assert not (tmp_path / "o" / "channel_map.json").exists()


def test_run_exits_1_when_no_entry_survives_and_2_when_the_lookup_fails(tmp_path, monkeypatch):
    ans = tmp_path / "a.json"
    ans.write_text(json.dumps({"map": [{"channel": "TMT1", "source": "paper", "quote": "not in the paper"}]}))
    assert ce.run("PXD1", tmp_path / "o", answer=ans, sources=SRC) == 1

    def boom(acc):
        raise RuntimeError("down")
    monkeypatch.setattr(ce, "gather", boom)  # a failed lookup is exit 2, not an empty map
    assert ce.run("PXD1", tmp_path / "p") == 2


def test_run_with_a_model_but_no_key_exits_2(tmp_path, monkeypatch):
    monkeypatch.delenv("LITELLM_API_KEY", raising=False)
    assert ce.run("PXD1", tmp_path / "o", model="m", sources=SRC) == 2


def test_a_channel_passage_late_in_a_long_paper_is_not_cut_off_by_position():
    filler = "\n".join(f"the cells were washed and the replicate flask {i} was kept" for i in range(3000))
    paper = filler + "\nsamples were labelled with TMT 126, 127N and 127C respectively\n" + "tail\n"
    text = ce.excerpts({"paper": paper})
    assert "labelled with TMT 126, 127N and 127C" in text and len(text) <= ce.CAPS["paper"] + 100


def test_verify_drops_a_quote_that_does_not_name_the_sample_it_is_used_for():
    src = {"paper": "Three replicates were labelled with 126, 127N, and 127C respectively"}
    ans = {"map": [{"channel": "TMT126", "sample": "WT 1", "source": "paper",
                    "quote": "labelled with 126, 127N, and 127C"}]}
    out = ce.verify(ans, src)
    assert out["map"] == [] and len(out["dropped"]) == 1


def test_verify_drops_a_quote_that_does_not_name_the_channel():
    src = {"paper": "the WT 1 culture was harvested at 48 h"}
    ans = {"map": [{"channel": "TMT126", "sample": "WT 1", "source": "paper", "quote": "WT 1 culture was harvested"}]}
    assert ce.verify(ans, src)["map"] == []


def test_verify_accepts_a_condition_in_place_of_the_sample_and_a_silac_channel_word():
    src = {"record": "Heavy-labeled cells were treated with ethanol for 48h."}
    ans = {"map": [{"channel": "heavy", "sample": "vehicle cells", "condition": "ethanol for 48h", "source": "record",
                    "quote": "Heavy-labeled cells were treated with ethanol for 48h"}]}
    assert len(ce.verify(ans, src)["map"]) == 1


def test_strong_channel_words_include_bare_reporter_numbers():
    assert ce.STRONG.findall("126 127N 131") == ["126", "127N", "131"]


def test_a_numeric_channel_table_outranks_generic_experiment_prose():
    prose = "\n".join(f"the experiment used a control and treated replicate {i}" for i in range(2000))
    paper = prose + "\n126: liver A, 127N: liver B, 127C: liver C, 128N: liver D\n"
    assert "126: liver A, 127N: liver B" in ce.excerpts({"paper": paper})


def test_a_large_deposit_file_is_read_only_up_to_the_byte_limit():
    chunks_served = []

    def chunks(size):
        for _ in range(1000):
            chunks_served.append(size)
            yield b"x" * size
    big = MagicMock(status_code=200)
    big.iter_content.side_effect = chunks
    files = {"other_files": ["sample_annotations.tsv"], "urls": {"sample_annotations.tsv": "https://h/s.tsv"}}
    out = ce._fetch_design_files(files, lambda url: big)
    assert len(out["deposit/sample_annotations.tsv"]) == ce.MAX_FILE
    assert sum(chunks_served) < ce.MAX_FILE + 2 * 65536 and big.close.called


def test_supplements_of_every_linked_paper_are_kept_apart():
    evidence = {"pride.json": "{}", "manuscript.txt": "first PMC1111111 second PMC2222222"}
    pages = {f"{ce.EPMC}/PMC1111111/supplementaryFiles": _resp(content=_zip({"t.txt": "channel one"})),
             f"{ce.EPMC}/PMC2222222/supplementaryFiles": _resp(content=_zip({"t.txt": "channel two"}))}
    out = ce.gather("PXD1", get=lambda url: pages.get(url, _resp(404)), fetch=lambda acc: evidence)
    supp = {k: v for k, v in out.items() if k.startswith("supp/")}
    assert sorted(supp.values()) == ["channel one", "channel two"]


def test_ask_refuses_to_send_the_key_over_plain_http():
    with pytest.raises(ValueError, match="https"):
        ce.ask("q", "m", "k", base="http://gateway.example.org/v1", post=MagicMock())


def test_run_with_a_model_but_no_gateway_url_exits_2(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_API_KEY", "k")
    monkeypatch.delenv("SDRF_LLM_BASE_URL", raising=False)
    assert ce.run("PXD1", tmp_path / "o", model="m", sources=SRC) == 2


def test_run_exits_2_and_keeps_the_bundle_when_the_model_call_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_API_KEY", "k")
    monkeypatch.setenv("SDRF_LLM_BASE_URL", "https://gateway.example.org/v1")

    def fail(*a, **k):
        raise ce.requests.RequestException("timeout")
    assert ce.run("PXD1", tmp_path / "o", model="m", sources=SRC, ask_fn=fail) == 2
    assert (tmp_path / "o" / "channel_bundle.txt").exists()
    assert not (tmp_path / "o" / "channel_map.json").exists()


def test_a_bundle_only_run_removes_the_map_of_an_earlier_run(tmp_path):
    (tmp_path / "o").mkdir()
    (tmp_path / "o" / "channel_map.json").write_text("{}")
    assert ce.run("PXD1", tmp_path / "o", sources=SRC) == 0
    assert not (tmp_path / "o" / "channel_map.json").exists()


def test_an_answer_of_europe_pmc_that_is_no_zip_gives_no_supplement():
    page = _resp(content=b"<?xml version='1.0'?><error>not available</error>")
    out = ce.gather("PXD1", get=lambda url: page,
                    fetch=lambda acc: {"pride.json": "{}", "manuscript.txt": "PMC1234567"})
    assert set(out) == {"record", "paper"}


def test_an_excel_supplement_is_read_and_its_rows_can_be_quoted():
    from tests.test_office_text import xlsx
    book = xlsx({"Samples": [["Channel", "Sample"], ["TMT126", "patient 7"]]})
    page = _resp(content=_zip({"Table_S1.xlsx": book}))
    out = ce.gather("PXD1", get=lambda url: page,
                    fetch=lambda acc: {"pride.json": "{}", "manuscript.txt": "PMC1234567"})
    answer = {"map": [{"channel": "TMT126", "sample": "patient 7", "source": "supp/Table_S1.xlsx",
                       "quote": "TMT126 patient 7"}]}
    assert len(ce.verify(answer, out)["map"]) == 1


def test_a_sample_sheet_after_large_matrices_is_kept():
    from tests.test_office_text import xlsx
    matrix = [["protein" * 10, i] for i in range(1500)]
    book = xlsx({f"M{n}": matrix for n in range(5)} | {"Samples": [["TMT126", "patient 7"]]})
    page = _resp(content=_zip({"Table_S1.xlsx": book}))
    out = ce.gather("PXD1", get=lambda url: page,
                    fetch=lambda acc: {"pride.json": "{}", "manuscript.txt": "PMC1234567"})
    assert len(out["supp/Table_S1.xlsx"]) <= ce.MAX_FILE
    assert "TMT126\tpatient 7" in ce.excerpts(out)
