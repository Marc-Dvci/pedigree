"""The browser page answers as the command line does.

web/test/parity.json holds the Python answers for the page's example models and others in its slice. This test
proves the file matches the Python code on the committed graph; `node web/test/parity.mjs` (CI's web job) proves the
browser code, on Relate's WebAssembly build and the page's slice, gives the same answers.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import relate

from pedigree.checks import check

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "web" / "test" / "parity.json"
MODELS = [
    "NousResearch/Hermes-3-Llama-3.1-8B",
    "RedHatAI/Llama-3.2-1B-Instruct-FP8-dynamic",
    "jinaai/jina-embeddings-v5-text-small-retrieval",
    "Comfy-Org/Qwen-Image-2.1",
    "Comfy-Org/ltx-2",
    "zerofata/L3.3-GeneticLemonade-Final-v2-70B",
    "mradermacher/Cthulhu-70B-v1-i1-GGUF",
    "casperhansen/llama-3.3-70b-instruct-awq",
    "meta-llama/Llama-3.1-8B-Instruct",
    "Unbabel/Tower-Plus-72B",  # declares CC BY-NC-SA 4.0 under a Qwen licence
    "Bl4ckSpaces/AllInOne-XL-V12.5",  # declares a licence the terms table does not hold (openrail)
    "tokyotech-llm/Llama-3.1-Swallow-70B-Instruct-v0.3",  # named as a base model, no card in the snapshot
    "Casual-Autopsy/L3-Umbral-Mind-RP-v3.0-8B",  # outside the traced family trees
    "DavidAU/L3-Dark-Planet-8B",  # an ancestor outside the traced family trees
    "Comfy-Org/USO_1.0_Repackaged",  # a non-commercial licence two steps up, behind two Apache-2.0 cards
    "neo4j/text2cypher-gemma-2-9b-it-finetuned-2024v1",  # declares the licence it inherits
    "TheBloke/Llama-2-7B-Chat-GGUF",  # inherits a licence the terms table does not hold (llama2)
]


def python_answers() -> list[dict[str, Any]]:
    conn = relate.connect(str(ROOT / "pedigree.rl"), read_only=True)
    try:
        out = []
        for model_id in MODELS:
            r = check(conn, model_id)
            out.append(
                {
                    "model": model_id,
                    "declared": r["declared"],
                    "upstream_licences": r["upstream_licences"],
                    "inherited": sorted(
                        [i["licence"], i["kind"], i["nearest"]["ancestor"], i["nearest"]["chain"]]
                        for i in r["inherited"]
                    ),
                    "differs": sorted([d["licence"], d["kind"]] for d in r["differs"]),
                    "naming": sorted([n["licence"], n["prefix"]] for n in r["naming"]),
                    "declared_terms": r["declared_terms"],
                    "lineage": r["lineage"],
                    "lineage_unknown": [[e["model"], e["not_in_snapshot"], e["steps"]] for e in r["lineage_unknown"]],
                    "unheld": [[u["licence"], u["nearest"]["ancestor"], u["nearest"]["steps"]] for u in r["unheld"]],
                }
            )
        return out
    finally:
        conn.close()


def test_the_parity_fixture_matches_the_python_answers() -> None:
    assert json.loads(FIXTURE.read_text(encoding="utf-8")) == python_answers()


if __name__ == "__main__":
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(python_answers(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {FIXTURE.relative_to(ROOT)}")
