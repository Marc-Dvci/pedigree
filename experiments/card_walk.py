"""A second reading of the pinned sources, written apart from Pedigree: no import from the `pedigree` package.

It reads the snapshot's rows (model id and tags), the Hub rows of the families' own models the snapshot leaves out,
the names behind `license:other` for those models, and the quoted clauses. It walks each model's declared base models
one card at a time, the way a person or a simple script would, and writes down what the cards say:

- every ancestor, its distance, whether its card is in the pinned sources, and the licence it declares;
- for each licence an ancestor declares: the nearest ancestors that declare it, and its quoted clauses if the clause
  table holds that licence;
- the ancestors with no card in the sources (the walk cannot go past them).

The evaluation's labels start from this walk and are then read by hand. The recursive-lookup arm of the evaluation
reads the same cards through `read_card` and `read_licence`.

Hub tag conventions: `license:<id>` names the licence; `base_model:<id>` names a base model, and
`base_model:<relation>:<id>` (relation finetune, adapter, merge or quantized) says how the model was made from it.
"""

from __future__ import annotations

import csv
import json
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RELATIONS = {"finetune", "adapter", "merge", "quantized"}
RESTRICTIVE = {"naming", "use_policy", "non_commercial", "user_threshold"}


@dataclass
class Card:
    id: str
    licence: str | None
    bases: dict[str, str] = field(default_factory=dict)  # base model id -> relation ("base" when the tag has none)
    downloads: int = 0


def _read_tags(model_id: str, tags: list[str]) -> tuple[str | None, dict[str, str]]:
    licence = None
    typed: dict[str, str] = {}
    plain: list[str] = []
    for tag in tags:
        if tag.startswith("license:") and licence is None:
            licence = tag[len("license:") :]
        elif tag.startswith("base_model:"):
            rest = tag[len("base_model:") :]
            relation, _, target = rest.partition(":")
            if relation in RELATIONS and target:
                typed[target] = relation
            else:
                plain.append(rest)
    bases = dict(typed)
    for target in plain:
        bases.setdefault(target, "base")
    bases.pop(model_id, None)
    return licence, bases


class Sources:
    """The pinned cards, indexed by id."""

    def __init__(self, snapshot: Path, root: Path = ROOT) -> None:
        import pyarrow.parquet as pq

        self.cards: dict[str, Card] = {}
        table = pq.read_table(snapshot, columns=["modelId", "tags", "downloads"])
        for model_id, tags, downloads in zip(
            table.column("modelId").to_pylist(),
            table.column("tags").to_pylist(),
            table.column("downloads").to_pylist(),
            strict=True,
        ):
            licence, bases = _read_tags(model_id, list(tags or []))
            self.cards[model_id] = Card(model_id, licence, bases, int(downloads or 0))
        for row in json.loads((root / "sources" / "owner-models.json").read_text(encoding="utf-8")):
            if row["modelId"] not in self.cards:
                licence, bases = _read_tags(row["modelId"], list(row.get("tags") or []))
                self.cards[row["modelId"]] = Card(row["modelId"], licence, bases, int(row.get("downloads") or 0))
        named = json.loads((root / "sources" / "other-licence-names.json").read_text(encoding="utf-8"))
        for model_id, name in named.items():
            card = self.cards.get(model_id)
            if card is not None and card.licence == "other":
                card.licence = name
        self.lower: dict[str, list[str]] = {}
        for model_id in self.cards:
            self.lower.setdefault(model_id.lower(), []).append(model_id)
        self.clauses: dict[str, list[dict[str, str]]] = {}
        with (root / "sources" / "obligations.csv").open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                self.clauses.setdefault(row["licence"], []).append(
                    {"kind": row["kind"], "clause": row["clause"], "text": row["text"], "source": row["source"]}
                )

    def resolve(self, model_id: str) -> str:
        """The id of the card a base model tag names: exact, or the one card with that id in another case."""
        if model_id in self.cards:
            return model_id
        same = self.lower.get(model_id.lower(), [])
        return same[0] if len(same) == 1 else model_id

    def card(self, model_id: str) -> dict[str, Any]:
        """What one card says, as the lookup arm's `read_card` returns it."""
        found = self.cards.get(self.resolve(model_id))
        if found is None:
            return {"model": model_id, "card_in_sources": False}
        return {
            "model": found.id,
            "card_in_sources": True,
            "licence": found.licence,
            "base_models": [{"model": self.resolve(b), "relation": r} for b, r in sorted(found.bases.items())],
        }

    def licence(self, licence_id: str) -> dict[str, Any]:
        """The quoted clauses of one licence, as the lookup arm's `read_licence` returns them."""
        rows = self.clauses.get(licence_id)
        if rows is None:
            return {"licence": licence_id, "clauses_held": False, "clauses": []}
        return {"licence": licence_id, "clauses_held": True, "clauses": rows}

    def walk(self, model_id: str) -> dict[str, Any]:
        """Every ancestor of a model with its distance, card and licence, and what the cards add up to."""
        start = self.resolve(model_id)
        steps: dict[str, int] = {start: 0}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            card = self.cards.get(current)
            if card is None:
                continue
            for base in card.bases:
                base_id = self.resolve(base)
                if base_id not in steps:
                    steps[base_id] = steps[current] + 1
                    queue.append(base_id)
        ancestors = []
        for ancestor, distance in sorted(steps.items(), key=lambda kv: (kv[1], kv[0])):
            if ancestor == start:
                continue
            card = self.cards.get(ancestor)
            ancestors.append(
                {
                    "model": ancestor,
                    "steps": distance,
                    "card_in_sources": card is not None,
                    "licence": card.licence if card else None,
                }
            )
        declared: dict[str, list[dict[str, Any]]] = {}
        for a in ancestors:
            if a["licence"]:
                declared.setdefault(a["licence"], []).append(a)
        inherits = []
        unheld = []
        for licence, by in sorted(declared.items()):
            nearest = min(a["steps"] for a in by)
            entry = {
                "licence": licence,
                "nearest": sorted(a["model"] for a in by if a["steps"] == nearest),
                "nearest_steps": nearest,
                "declared_by": sorted(a["model"] for a in by),
            }
            if licence in self.clauses:
                entry["clauses"] = sorted(r["kind"] for r in self.clauses[licence])
                entry["restrictive"] = sorted({r["kind"] for r in self.clauses[licence]} & RESTRICTIVE)
                inherits.append(entry)
            else:
                unheld.append(entry)
        own = self.cards.get(start)
        return {
            "model": start,
            "card_in_sources": own is not None,
            "declared": own.licence if own else None,
            "bases": [{"model": self.resolve(b), "relation": r} for b, r in sorted(own.bases.items())] if own else [],
            "ancestors": ancestors,
            "inherits": inherits,
            "unheld": unheld,
            "no_card": [a["model"] for a in ancestors if not a["card_in_sources"]],
        }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="+")
    ap.add_argument("--snapshot", type=Path, default=ROOT.parent / "lab" / "snapshot-cols.parquet")
    a = ap.parse_args()
    sources = Sources(a.snapshot)
    for m in a.models:
        print(json.dumps(sources.walk(m), indent=2))
