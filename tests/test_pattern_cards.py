"""Pattern cards: worked examples of the most common SDRF patterns (skills/sdrf-annotate/references/patterns)."""
import re
from pathlib import Path

import pytest
import yaml

CARDS = Path(__file__).resolve().parents[1] / "skills/sdrf-annotate/references/patterns"
SECTIONS = ["## Correct", "## Common mistake", "## Why", "## Where to find the values"]
TRIGGER_KEYS = {"label", "modification", "file_words", "columns", "record_words"}
MAX_BODY = 1500


def cards():
    return sorted(p for p in CARDS.glob("*.md") if p.name != "README.md")


def split(path):
    """(front matter, body): the front matter is the YAML between the first two `---` lines."""
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---\n", 2)
    return yaml.safe_load(front), body


def fenced_blocks(text):
    return re.findall(r"```[^\n]*\n(.*?)```", text, re.S)


def test_there_are_cards():
    assert len(cards()) >= 10


@pytest.mark.parametrize("path", cards(), ids=lambda p: p.stem)
def test_card_schema(path):
    meta, body = split(path)
    assert meta["id"] == path.stem
    assert meta["title"] and meta["priority"] in (1, 2, 3)
    assert re.fullmatch(r"PXD\d{6}", meta["source"])
    assert meta["triggers"] and set(meta["triggers"]) <= TRIGGER_KEYS
    assert all(isinstance(v, list) and v for v in meta["triggers"].values())
    for rx in meta["triggers"].get("file_words", []) + meta["triggers"].get("record_words", []):
        re.compile(rx)
    checks = meta.get("check", [])
    assert all(re.fullmatch(r"(label|design|channel)\.[a-z-]+", c) for c in ([checks] if isinstance(checks, str) else checks))
    assert [line for line in body.splitlines() if line.startswith("## ")] == SECTIONS
    assert len(body) <= MAX_BODY, f"body is {len(body)} characters"


@pytest.mark.parametrize("path", cards(), ids=lambda p: p.stem)
@pytest.mark.parametrize("section", ["## Correct", "## Common mistake"])
def test_example_blocks_are_rectangular_tsv(path, section):
    _, body = split(path)
    part = body.split(section, 1)[1].split("\n## ", 1)[0]
    blocks = fenced_blocks(part)
    assert blocks, f"no TSV block under {section}"
    lines = [line for line in blocks[0].splitlines() if line.strip()]
    assert len(lines) >= 2, "a header and at least one row"
    assert all(line.count("\t") == lines[0].count("\t") for line in lines)


def test_readme_lists_every_card():
    readme = (CARDS / "README.md").read_text(encoding="utf-8")
    assert {p.stem for p in cards()} == set(re.findall(r"\]\(([\w-]+)\.md\)", readme))
