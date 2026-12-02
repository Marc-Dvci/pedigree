"""Population figures and the browser page's data, all computed in Cypher on pedigree.rl.

    python experiments/population.py

Writes evidence/stats.json (every population figure the README quotes) and web/data/ (the slice of the graph the page
loads, the check queries and the same figures). Third-party models only: the families' own releases are left out.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import relate  # noqa: E402

from pedigree import stats  # noqa: E402
from pedigree.checks import FAMILIES, rows  # noqa: E402
from pedigree.export import export  # noqa: E402


def main() -> None:
    conn = relate.connect(str(ROOT / "pedigree.rl"), read_only=True)
    try:
        start = time.perf_counter()
        figures = stats.summary(conn, exclude=FAMILIES)
        seconds = round(time.perf_counter() - start, 2)
        snapshot = dict(rows(conn, "MATCH (s:Snapshot) RETURN properties(s) AS p")[0]["p"])
        result = {
            **figures,
            "excluded_owners": FAMILIES,
            "snapshot": snapshot,
            "seconds": seconds,
            "coverage": stats.coverage(conn),
            "card_and_parents": stats.card_and_parents(conn, exclude=FAMILIES),
        }
        # The slice always holds the page's examples and the models the parity check compares (web/test/parity.json).
        examples = json.loads((ROOT / "web" / "data" / "examples.json").read_text(encoding="utf-8"))
        parity = [m["model"] for m in json.loads((ROOT / "web" / "test" / "parity.json").read_text(encoding="utf-8"))]
        sliced = export(conn, ROOT / "web" / "data", stats=result, include=examples + parity)
    finally:
        conn.close()
    (ROOT / "evidence" / "stats.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
    print(f"population figures in {seconds} s; page slice: {sliced['models']} models")


if __name__ == "__main__":
    main()
