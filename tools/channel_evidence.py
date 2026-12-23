"""Find the channel-to-sample map of a multiplexed study, with quotes that can be checked.

For a smaller model (or a hurried agent) the hard part of Step 6.1 is not reading, it is knowing where to look and not
inventing. This module does the looking and the checking; the model only reads a short, labelled bundle and answers in
a fixed shape.

- ``gather``    the evidence texts: the PRIDE record, the paper, the paper's supplementary tables (text, Excel, Word; Europe PMC) and
                the small design-like files of the deposit (MaxQuant parameter and design files, sample sheets).
- ``excerpts``  only the passages that mention channels, labels or sample layout, each tagged with its source id.
- ``prompt``    the question and the answer contract for the model.
- ``verify``    keeps an answer entry only if its quote occurs word for word in the source it names.

The model's answer is a claim; ``verify`` is what makes it evidence. An entry whose quote is not in the source is
dropped and reported, never repaired.
"""

from __future__ import annotations

import io
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Callable

import requests

from tools import fetch_record
from tools.office_text import OFFICE_SUFFIXES, office_text

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
SUPPLEMENT_SUFFIXES = (".txt", ".tsv", ".csv", ".xml")
DESIGN_NAME = re.compile(r"(mqpar|experimentaldesign|summary|design|layout|sample|annotation|metadata|\.sdrf)", re.I)
MAX_OFFICE = 30_000_000  # bytes of one Excel or Word supplement; a larger one is skipped
MAX_FILE = 400_000  # bytes read from one supplementary or deposit file
CHUNK = 65_536  # bytes per streamed read
MAX_TEXT = 120_000  # characters kept per source before excerpting
CHANNEL = re.compile(
    r"(TMT|iTRAQ|SILAC|channel|reporter|label(?:l?ed|ing)?|plex|\b1[23]\d[NC]?\b|\bpool|bridge|reference|"
    r"replicate|fraction|control|treated|mixture|experiment)", re.I)
STRONG = re.compile(r"(TMT|iTRAQ|SILAC|reporter|channel|plex|\b1[23]\d[NC]?\b)", re.I)
WINDOW = 3  # lines of context on each side of a match
# characters one source may add to the bundle: tables the paper's authors wrote come first and get the most room,
# a long machine-written parameter file the least
CAPS = {"supp/": 25_000, "deposit/": 6_000, "paper": 25_000, "record": 6_000}

ANSWER_SHAPE = {
    "plex": "e.g. TMT10plex, TMTpro16, SILAC 2-plex, or null",
    "sets": "number of separate labelled sets, or null if the evidence does not say",
    "map": [{"set": "1", "channel": "TMT126", "sample": "name as the source calls it", "condition": "or null",
             "source": "source id from the bundle", "quote": "text copied word for word from that source"}],
    "unknown": ["what the sources do not say"],
}


def _bounded(r: requests.Response) -> bytes:
    """At most ``MAX_FILE`` bytes of a streamed response; the rest is never downloaded."""
    data = bytearray()
    try:
        for chunk in r.iter_content(CHUNK):
            data += chunk
            if len(data) >= MAX_FILE:
                break
    finally:
        r.close()
    return bytes(data[:MAX_FILE])


def _get(url: str) -> requests.Response:
    return requests.get(url, timeout=60, stream=True)


def _fetch_supplements(pmcid: str, get: Callable[[str], requests.Response], prefix: str = "supp/") -> dict[str, str]:
    """Text, Excel and Word files of the paper's Europe PMC supplementary zip, named ``<prefix><file>``."""
    r = get(f"{EPMC}/{pmcid}/supplementaryFiles")
    if r.status_code != 200 or not r.content:  # a zip has to be read whole
        return {}
    if not zipfile.is_zipfile(io.BytesIO(r.content)):  # Europe PMC answers some papers with an XML error and status 200
        return {}
    out: dict[str, str] = {}
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        for info in z.infolist():
            name = info.filename.rsplit("/", 1)[-1]
            if name.lower().endswith(SUPPLEMENT_SUFFIXES) and info.file_size <= MAX_FILE * 5:
                out[f"{prefix}{name}"] = z.read(info)[:MAX_FILE].decode("utf-8", "replace")
            elif name.lower().endswith(OFFICE_SUFFIXES) and info.file_size <= MAX_OFFICE:
                text = office_text(name, z.read(info), limit=MAX_FILE)
                if text:
                    out[f"{prefix}{name}"] = text
    return out


def _fetch_design_files(files: dict, get: Callable[[str], requests.Response]) -> dict[str, str]:
    out: dict[str, str] = {}
    for name in files.get("other_files", []):
        url = (files.get("urls") or {}).get(name)
        if url and name.lower().endswith(SUPPLEMENT_SUFFIXES) and DESIGN_NAME.search(name) and not name.endswith(".sdrf.tsv"):
            r = get(url)
            if r.status_code == 200:
                out[f"deposit/{name}"] = _bounded(r).decode("utf-8", "replace")
            else:
                r.close()
    return out


def gather(accession: str, pmcid: str | None = None, get: Callable[[str], requests.Response] | None = None,
           fetch: Callable[[str], dict[str, str]] | None = None) -> dict[str, str]:
    """{source id: text}. ``get`` and ``fetch`` are injectable for tests; the network is used otherwise."""
    get = get or _get
    evidence = (fetch or fetch_record.fetch)(accession)
    sources = {"record": evidence.get("pride.json", ""), "paper": evidence.get("manuscript.txt", "")}
    pmcids = [pmcid] if pmcid else _pmcids(sources["paper"])
    for p in pmcids:  # every linked paper; with several, file names are kept apart by paper
        sources.update(_fetch_supplements(p, get, "supp/" if len(pmcids) == 1 else f"supp/{p}/"))
    if evidence.get("files.json"):
        sources.update(_fetch_design_files(json.loads(evidence["files.json"]), get))
    return {k: v[:MAX_TEXT * 4] for k, v in sources.items() if v}


def _pmcids(paper: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"\bPMC\d{5,9}\b", paper)))


def _best_windows(lines: list[str], cap: int) -> set[int]:
    """Line numbers of the windows around channel words, strongest first, until ``cap`` characters are used.

    Cutting a long paper by position would drop a methods passage that sits late in the text, so the windows are
    ranked by how many channel words they hold and then put back in document order.
    """
    scored = []
    for i, line in enumerate(lines):
        if CHANNEL.search(line):
            lo, hi = max(0, i - WINDOW), min(len(lines), i + WINDOW + 1)
            scored.append((len(STRONG.findall(line)) * 3 + len(CHANNEL.findall(line)), i, lo, hi))
    keep: set[int] = set()
    used = 0
    for _, _, lo, hi in sorted(scored, key=lambda w: (-w[0], w[1])):
        new = [j for j in range(lo, hi) if j not in keep]
        cost = sum(len(lines[j]) + 1 for j in new)
        if used + cost > cap:
            continue
        keep.update(new)
        used += cost
    return keep


def excerpts(sources: dict[str, str], limit: int = 60_000) -> str:
    """The passages worth reading, each under ``[source id]``. Order: deposit and supplement first (they are tables)."""
    order = sorted(sources, key=lambda s: (0 if s.startswith("supp/") else 1 if s.startswith("deposit/") else 2 if s == "paper" else 3, s))
    blocks, used = [], 0
    for sid in order:
        lines = sources[sid].replace("\r", "").split("\n")
        cap = next((c for prefix, c in CAPS.items() if sid.startswith(prefix)), 6_000)
        keep: set[int] = set()
        if sid.startswith("supp/") and len(sources[sid]) <= cap and CHANNEL.search(sources[sid]):
            keep.update(range(len(lines)))  # a table the authors wrote: a row that names no channel word is still a row
        else:
            keep = _best_windows(lines, cap)
        if not keep:
            continue
        text = "\n".join(lines[i] for i in sorted(keep))[:cap]
        block = f"[{sid}]\n{text}\n"
        if used + len(block) > limit:
            block = block[: max(0, limit - used)]
        blocks.append(block)
        used += len(block)
        if used >= limit:
            break
    return "\n".join(blocks)


def prompt(accession: str, bundle: str) -> str:
    return (
        f"Study {accession}. From the sources below only, state which sample is in which label channel.\n"
        "Rules: answer only from the text; if a channel's sample is not stated, leave it out and say so under "
        "'unknown'. Copy `quote` word for word from the named source; a quote that is not in the source is discarded. "
        "List every channel the sources name, one entry each; do not stop after a few. "
        "Do not infer a map from the order of file names. If the sources describe several labelled sets, say how many "
        "and give the set number per entry. Answer with one JSON object and nothing else, shaped like:\n"
        f"{json.dumps(ANSWER_SHAPE)}\n\nSOURCES\n{bundle}"
    )


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _alnum(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", str(text or "").lower())


def _channel_core(channel: str) -> str:
    """``TMT127N`` -> ``127n``, ``TMTpro 134C`` -> ``134c``, ``SILAC heavy`` -> ``heavy``."""
    c = _alnum(channel)
    m = re.search(r"1[123]\d[nc]?", c)
    if m:
        return m.group(0)
    return next((w for w in ("light", "medium", "heavy") if w in c), c)


def _supports(entry: dict, quote: str) -> bool:
    """The quote names the channel and the sample (or its condition), so it can back this entry."""
    q = _alnum(quote)
    core = _channel_core(entry.get("channel", ""))
    names = [_alnum(entry.get(k)) for k in ("sample", "condition")]
    return bool(core) and core in q and any(n and n in q for n in names)


def verify(answer: dict, sources: dict[str, str]) -> dict:
    """Keep the map entries whose quote occurs in the source they name and names both the channel and the sample
    (or condition) the entry assigns to it; report the rest. A kept entry is a checked candidate, not proof: the
    annotator still reads the quote."""
    kept, dropped = [], []
    normed = {sid: _norm(t) for sid, t in sources.items()}
    for entry in answer.get("map") or []:
        quote, sid = _norm(str(entry.get("quote", ""))), entry.get("source")
        if len(quote) >= 6 and sid in normed and quote in normed[sid] and _supports(entry, quote):
            kept.append(entry)
        else:
            dropped.append(entry)
    return {**answer, "map": kept, "dropped": dropped}


def ask(text: str, model: str, key: str, base: str,
        post: Callable[..., requests.Response] | None = None) -> dict:
    """One chat call to an OpenAI-compatible gateway; returns the parsed JSON object of the reply.

    The key travels in a header, so the gateway must be https (a local gateway on localhost is allowed)."""
    host = re.sub(r"^[a-z]+://", "", base).split("/")[0].split(":")[0]
    if not base.startswith("https://") and host not in ("localhost", "127.0.0.1"):
        raise ValueError(f"refusing to send the API key to {base}: use an https gateway URL")
    post = post or requests.post
    r = post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=300,
             json={"model": model, "max_tokens": 20000, "messages": [{"role": "user", "content": text}]})
    r.raise_for_status()
    content = r.json()["choices"][0]["message"]["content"] or ""
    m = re.search(r"\{.*\}", content, re.S)
    if not m:
        raise ValueError("the model answered without a JSON object (finish_reason=%s)"
                         % r.json()["choices"][0].get("finish_reason"))
    return json.loads(m.group(0))


def run(accession: str, out_dir: str | Path, model: str | None = None, answer: str | Path | None = None,
        sources: dict[str, str] | None = None, ask_fn: Callable[..., dict] | None = None) -> int:
    """Write ``<out>/channel_sources/`` (the evidence texts), ``channel_bundle.txt`` and, when there is an answer,
    ``channel_map.json``. The answer is either ``answer`` (a JSON file an agent wrote from the bundle) or the reply of
    ``model`` on the gateway (URL in SDRF_LLM_BASE_URL, key in LITELLM_API_KEY). Exit 0 with at least one verified
    entry, 1 with none, 2 when a lookup or the model call fails.
    """
    out = Path(out_dir)
    stale = out / "channel_map.json"
    try:
        sources = sources if sources is not None else gather(accession)
    except Exception as e:  # a failed lookup must not look like "no map"
        print(f"channel-evidence: lookup failed: {e}")
        return 2
    out.mkdir(parents=True, exist_ok=True)
    stale.unlink(missing_ok=True)  # a map left by an earlier run must not sit beside this run's evidence
    for sid, text in sources.items():
        path = out / "channel_sources" / (sid.replace("/", "__") + ".txt")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    bundle = excerpts(sources)
    (out / "channel_bundle.txt").write_text(prompt(accession, bundle), encoding="utf-8")
    print(f"sources: {', '.join(sorted(sources))}; bundle {len(bundle)} characters -> {out / 'channel_bundle.txt'}")
    if answer:
        reply = json.loads(Path(answer).read_text(encoding="utf-8"))
    elif model:
        key, base = os.environ.get("LITELLM_API_KEY", ""), os.environ.get("SDRF_LLM_BASE_URL", "")
        if not key or not base:
            print("channel-evidence: --model needs LITELLM_API_KEY and SDRF_LLM_BASE_URL (an OpenAI-compatible https URL)")
            return 2
        try:
            reply = (ask_fn or ask)(prompt(accession, bundle), model, key, base)
        except (requests.RequestException, ValueError, KeyError, IndexError) as e:
            print(f"channel-evidence: model call failed: {e}; the bundle is kept, answer it with --answer")
            return 2
    else:
        return 0  # bundle only: the caller reads it and answers with --answer
    checked = verify(reply, sources)
    (out / "channel_map.json").write_text(json.dumps(checked, indent=1), encoding="utf-8")
    print(f"verified entries: {len(checked['map'])}; dropped (quote not in its source): {len(checked['dropped'])}; "
          f"unknown: {len(checked.get('unknown') or [])}")
    return 0 if checked["map"] else 1
