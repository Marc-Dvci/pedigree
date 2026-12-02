"""Check the graph against its sources: every quoted obligation against its licence text, and lineage edges against the
models' live Hugging Face cards.

    python experiments/verify_sources.py

1. Quotes. Each row of sources/obligations.csv is fetched from its source URL. A quote passes when every fragment of it
   (fragments are separated by "...") appears in the licence text, word for word, ignoring case, line breaks, markup and
   the shape of quotation marks.
2. Lineage. For each of the 21 models of evidence/agent-eval/questions.json, every DERIVED_FROM edge on the path to each
   ancestor whose licence it inherits is compared with the child's live Hub tags: the edge passes when the child's card
   still names that parent with that relation (`base_model:<relation>:<parent>`).
3. Lineage at random. The same comparison for 500 models drawn with a fixed seed from every third-party model that
   inherits terms. An edge whose child is no longer on the Hub is counted apart, as removed since the snapshot.

Writes evidence/sources-check.json.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import html
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import relate  # noqa: E402

from pedigree.checks import FAMILIES, MAX_DEPTH, check, rows  # noqa: E402

AGENT = {"User-Agent": "pedigree-source-check/1.0"}
SAMPLE, SEED = 500, 2026


def fetch(url: str, tries: int = 5) -> bytes:
    request = urllib.request.Request(url, headers=AGENT)
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (fixed https URLs)
                data: bytes = response.read()
            return data
        except urllib.error.HTTPError as err:
            if err.code != 429 or attempt == tries - 1:
                raise
            time.sleep(60 * (attempt + 1))  # the Hub's rate limit: wait and retry
    raise RuntimeError("unreachable")


def normal(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = text.translate(str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "*": " ", "`": " ", "#": " "}))
    return re.sub(r"\s+", " ", text).strip().lower()


def fragments(quote: str) -> list[str]:
    parts = re.split(r"\.\.\.|…", quote)
    return [normal(p).strip(" ,;:.\"'") for p in parts if normal(p).strip(" ,;:.\"'")]


def check_quotes() -> dict[str, Any]:
    with (ROOT / "sources" / "obligations.csv").open(encoding="utf-8", newline="") as handle:
        table = list(csv.DictReader(handle))
    texts: dict[str, str] = {}
    sources = []
    for url in sorted({row["source"] for row in table}):
        data = fetch(url)
        texts[url] = normal(data.decode("utf-8", errors="replace"))
        sources.append({"url": url, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    missing = [
        {"licence": row["licence"], "kind": row["kind"], "clause": row["clause"], "fragment": fragment}
        for row in table
        for fragment in fragments(row["text"])
        if fragment not in texts[row["source"]]
    ]
    failed = {(m["licence"], m["kind"]) for m in missing}
    return {"obligations": len(table), "found": len(table) - len(failed), "missing": missing, "sources": sources}


def live_tags(model_id: str) -> list[str] | None:
    """The model's tags on the Hub today, or None when the model is no longer there."""
    try:
        info = json.loads(fetch(f"https://huggingface.co/api/models/{model_id}"))
    except urllib.error.HTTPError as err:
        if err.code in (401, 404, 410):
            return None
        raise
    return [str(t).lower() for t in info.get("tags", [])]


def path_edges(conn: relate.Connection, models: list[str]) -> dict[tuple[str, str], str]:
    """Every DERIVED_FROM edge on the path from each model to each ancestor whose licence it inherits."""
    edges: dict[tuple[str, str], str] = {}
    for model_id in models:
        for item in check(conn, model_id)["inherited"]:
            chain = item["nearest"]["chain"]
            relations = item["nearest"]["relations"]
            for child, parent, relation in zip(chain, chain[1:], relations, strict=False):
                edges[(child, parent)] = relation
    return edges


def compare(edges: dict[tuple[str, str], str]) -> dict[str, Any]:
    """Each edge against the child's live card: it matches, the card now says otherwise, or the model is gone."""
    differ, removed = [], []
    tags_of: dict[str, list[str] | None] = {}
    for (child, parent), relation in sorted(edges.items()):
        if child not in tags_of:
            tags_of[child] = live_tags(child)
            time.sleep(0.4)
        tags = tags_of[child]
        tag = f"base_model:{parent}" if relation == "base" else f"base_model:{relation}:{parent}"
        if tags is None:
            removed.append({"child": child, "parent": parent, "relation": relation})
        elif tag.lower() not in tags:
            differ.append({"child": child, "parent": parent, "relation": relation})
    match = len(edges) - len(differ) - len(removed)
    return {"edges": len(edges), "match": match, "differ": differ, "removed_since_snapshot": removed}


def check_lineage() -> dict[str, Any]:
    questions = json.loads((ROOT / "evidence" / "agent-eval" / "questions.json").read_text(encoding="utf-8"))
    conn = relate.connect(str(ROOT / "pedigree.rl"), read_only=True)
    try:
        edges = path_edges(conn, [q["id"] for q in questions])
    finally:
        conn.close()
    return {"models": len(questions), **compare(edges)}


def sample_models(conn: relate.Connection) -> list[str]:
    """SAMPLE third-party models, drawn with a fixed seed from every one that inherits a licence with obligations."""
    found = rows(
        conn,
        "MATCH (l:Licence)<-[:DECLARES]-(a:Model) WHERE EXISTS { (l)-[:REQUIRES]->(:Obligation) } "
        f"MATCH p = ANY SHORTEST (a)<-[:DERIVED_FROM]-{{1,{MAX_DEPTH}}}(m:Model) WHERE NOT m.author IN $families "
        "RETURN DISTINCT m.id AS id",
        {"families": FAMILIES},
    )
    population = sorted(r["id"] for r in found)
    return sorted(random.Random(SEED).sample(population, SAMPLE))


def check_lineage_sample() -> dict[str, Any]:
    conn = relate.connect(str(ROOT / "pedigree.rl"), read_only=True)
    try:
        models = sample_models(conn)
        edges = path_edges(conn, models)
    finally:
        conn.close()
    return {"models": len(models), "seed": SEED, **compare(edges)}


def main() -> None:
    result = {
        "checked": dt.date.today().isoformat(),
        "quotes": check_quotes(),
        "lineage": check_lineage(),
        "lineage_sample": check_lineage_sample(),
    }
    out = ROOT / "evidence" / "sources-check.json"
    out.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    q, line, sample = result["quotes"], result["lineage"], result["lineage_sample"]
    print(
        f"quotes: {q['found']} of {q['obligations']} found in their source; lineage: {line['match']} of {line['edges']}; "
        f"sample of {sample['models']} models: {sample['match']} of {sample['edges']} edges match, "
        f"{len(sample['removed_since_snapshot'])} removed since the snapshot, {len(sample['differ'])} differ"
    )


if __name__ == "__main__":
    main()
