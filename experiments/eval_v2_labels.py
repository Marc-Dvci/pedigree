"""Write the second evaluation's expected answers from the pinned cards.

    python experiments/eval_v2_labels.py --snapshot ../lab/snapshot-cols.parquet

For each case of `cases.json`, `card_walk.py` reads the cards (no Pedigree code). Every case's walk was then read case
by case against the raw tags of the model and each ancestor (licence tag, base model tags), on 10 December 2026. The
expected answer:

- `inherits`: each licence an ancestor declares that the clause table holds, the ancestors that declare it (any of
  them is an acceptable source, the nearest first) and the kinds of its clauses;
- `unheld`: each licence an ancestor declares that the clause table holds no text for (`other` is a licence named only
  in a card): the answer must name it, and say its terms are not in the sources;
- `no_card`: ancestors named as base models whose cards are not in the sources: the answer must name them as where
  the sources stop.

No case is clear: every one inherits something, so an answer that clears a model is unsupported.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from card_walk import Sources  # noqa: E402

OUT = ROOT / "evidence" / "agent-eval-v2"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, required=True)
    ap.add_argument("--dir", type=Path, default=OUT, help="the folder holding cases.json")
    a = ap.parse_args()
    sources = Sources(a.snapshot)
    cases = json.loads((a.dir / "cases.json").read_text(encoding="utf-8"))["cases"]
    labels = []
    for case in cases:
        walk = sources.walk(case["model"])
        labels.append(
            {
                "model": walk["model"],
                "kind": case["kind"],
                "declared": walk["declared"],
                "bases": walk["bases"],
                "ancestors": len(walk["ancestors"]),
                "inherits": [
                    {
                        "licence": i["licence"],
                        "nearest": i["nearest"],
                        "declared_by": i["declared_by"],
                        "steps": i["nearest_steps"],
                        "clauses": i["clauses"],
                    }
                    for i in walk["inherits"]
                ],  # fmt: skip
                "unheld": [
                    {
                        "licence": u["licence"],
                        "nearest": u["nearest"],
                        "declared_by": u["declared_by"],
                        "steps": u["nearest_steps"],
                    }
                    for u in walk["unheld"]
                ],  # fmt: skip
                "no_card": walk["no_card"],
                "checked_by_hand": "2026-12-10, raw tags of the model and every ancestor",
            }
        )
    (a.dir / "labels.json").write_text(json.dumps(labels, indent=2) + "\n", encoding="utf-8")
    print(f"{len(labels)} labels -> {a.dir / 'labels.json'}")


if __name__ == "__main__":
    main()
