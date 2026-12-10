"""Draw the second evaluation's cases: 24 models no earlier evaluation, example or test used, six of each kind.

    python experiments/eval_v2_cases.py --snapshot ../lab/snapshot-cols.parquet

Scope: third-party models (not published by the families' owners) in the lineage graph, whose card is in the pinned
snapshot, with at least 100 downloads in it, and whose family tree stays inside the traced family trees: no ancestor
sits outside them, where `check_model` names the base model and stops following. Every model named in the README, the
docs, the page's examples, the parity check, the first evaluation or `eval_v2_seen.txt` is left out. Each candidate's
kind comes from `card_walk.py`, which reads the cards without Pedigree:

- missing: a branch ends at a base model with no card in the sources, or an ancestor declares a licence the clause
  table holds no text for (including `other`, a licence named only in a card);
- conflicting: the model declares a licence, and inherits restrictive terms (naming, use policy, non-commercial, user
  threshold) from a different one;
- multi: two or more base models, or the nearest ancestor declaring a licence is two or more steps up;
- one hop: one base model, which declares every licence the model inherits.

A model takes the first kind it fits in that order. Six per kind are drawn with a fixed seed.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT))

from card_walk import Sources  # noqa: E402

FAMILY_OWNERS = {
    "meta-llama", "google", "Qwen", "mistralai", "deepseek-ai", "microsoft", "openai", "black-forest-labs",
    "stabilityai", "stable-diffusion-v1-5", "CompVis",
}  # fmt: skip
KINDS = ["one hop", "multi", "conflicting", "missing"]
PER_KIND = 6
SEED = 20261211
MIN_DOWNLOADS = 100
OUT = ROOT / "evidence" / "agent-eval-v2"


def used_elsewhere() -> set[str]:
    """Every model id the repository already names."""
    texts = [ROOT / "README.md", ROOT / "web" / "data" / "examples.json", ROOT / "web" / "test" / "parity.json"]
    texts += list((ROOT / "docs").glob("*.md")) + [ROOT / "evidence" / "agent-eval" / "questions.json"]
    texts += [ROOT / "experiments" / "eval_v2_seen.txt"]
    pattern = re.compile(r"[A-Za-z0-9][\w.-]*/[\w.-]+")
    found: set[str] = set()
    for path in texts:
        if path.exists():
            found |= set(pattern.findall(path.read_text(encoding="utf-8")))
    return found


def kind_of(walk: dict) -> str | None:
    if not (walk["inherits"] or walk["unheld"] or walk["no_card"]):
        return None
    if walk["no_card"] or walk["unheld"]:
        return "missing"
    own = walk["declared"]
    if own and own != "other" and any(i["licence"] != own and i["restrictive"] for i in walk["inherits"]):
        return "conflicting"
    if len(walk["bases"]) >= 2 or any(i["nearest_steps"] >= 2 for i in walk["inherits"]):
        return "multi"
    if len(walk["bases"]) == 1:
        return "one hop"
    return None


def main() -> None:
    import relate

    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    sources = Sources(a.snapshot)
    in_snapshot = set(__import__("pyarrow.parquet", fromlist=["x"]).read_table(a.snapshot, columns=["modelId"])
                      .column("modelId").to_pylist())  # fmt: skip
    conn = relate.connect(str(ROOT / "pedigree.rl"), read_only=True)
    try:
        in_graph = {r["id"] for r in conn.execute("MATCH (m:Model) RETURN m.id AS id")}
    finally:
        conn.close()
    skip = used_elsewhere()
    candidates = sorted(
        m
        for m in in_graph & in_snapshot
        if m.split("/", 1)[0] not in FAMILY_OWNERS and m not in skip and sources.cards[m].downloads >= MIN_DOWNLOADS
    )
    by_kind: dict[str, list[str]] = {k: [] for k in KINDS}
    for m in candidates:
        kind = kind_of(sources.walk(m))
        if kind:
            by_kind[kind].append(m)
    before = sum(len(v) for v in by_kind.values())
    # Scope only: Pedigree's graph says where it stops following a tree. The labels still come from the cards.
    from pedigree.checks import beyond

    conn = relate.connect(str(ROOT / "pedigree.rl"), read_only=True)
    try:
        for kind in KINDS:
            by_kind[kind] = [m for m in by_kind[kind] if not any(not e["not_in_snapshot"] for e in beyond(conn, m))]
    finally:
        conn.close()
    rng = random.Random(a.seed)
    cases = []
    for kind in KINDS:
        for m in sorted(rng.sample(by_kind[kind], PER_KIND)):
            cases.append({"model": m, "kind": kind})
    a.out.mkdir(parents=True, exist_ok=True)
    pool = {k: len(v) for k, v in by_kind.items()}
    (a.out / "cases.json").write_text(
        json.dumps({"seed": a.seed, "min_downloads": MIN_DOWNLOADS, "traced_only": True,
                    "candidates": len(candidates), "pool": pool, "cases": cases}, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )  # fmt: skip
    print(
        f"{len(candidates)} candidates, {before} of a kind, {sum(pool.values())} inside the traced trees; pool {pool}"
    )
    print(f"{len(cases)} cases -> {a.out / 'cases.json'}")


if __name__ == "__main__":
    main()
