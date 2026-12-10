"""The second evaluation's figures the README quotes, re-graded from the committed answers against the labels."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evidence" / "agent-eval-v2"


def lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


@pytest.fixture(scope="module")
def summary(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    folder = tmp_path_factory.mktemp("eval")
    for path in EVAL.iterdir():
        if path.name in ("cases.json", "labels.json") or path.name.startswith("runs-"):
            shutil.copy(path, folder / path.name)
    subprocess.run(
        [sys.executable, "experiments/agent_eval_v2.py", "grade", "--dir", str(folder)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return dict(json.loads((folder / "summary.json").read_text(encoding="utf-8")))


def test_the_committed_summary_is_what_the_answers_give(summary: dict[str, Any]) -> None:
    assert json.loads((EVAL / "summary.json").read_text(encoding="utf-8")) == summary


def test_no_case_was_used_before() -> None:
    cases = json.loads((EVAL / "cases.json").read_text(encoding="utf-8"))
    models = {c["model"] for c in cases["cases"]}
    earlier = {q["id"] for q in json.loads((ROOT / "evidence/agent-eval/questions.json").read_text("utf-8"))}
    seen_file = (ROOT / "experiments/eval_v2_seen.txt").read_text("utf-8")
    seen = {line for line in seen_file.splitlines() if line and not line.startswith("#")}
    assert len(models) == 24 and cases["traced_only"]
    assert sorted(c["kind"] for c in cases["cases"]) == sorted(["one hop", "multi", "conflicting", "missing"] * 6)
    assert not models & (earlier | seen)
    labelled = [label["model"] for label in json.loads((EVAL / "labels.json").read_text("utf-8"))]
    assert labelled == [c["model"] for c in cases["cases"]]


def test_every_case_stays_inside_the_traced_trees() -> None:
    relate = pytest.importorskip("relate")
    from pedigree.checks import beyond

    conn = relate.connect(str(ROOT / "pedigree.rl"), read_only=True)
    try:
        for case in json.loads((EVAL / "cases.json").read_text(encoding="utf-8"))["cases"]:
            assert not [e for e in beyond(conn, case["model"]) if not e["not_in_snapshot"]], case["model"]
    finally:
        conn.close()


def test_check_model_is_as_accurate_as_the_card_walk_with_fewer_calls(summary: dict[str, Any]) -> None:
    relate, walk = summary["qwen4-max / relate"], summary["qwen4-max / lookup"]
    assert (relate["exact"], walk["exact"], relate["answers"], walk["answers"]) == (24, 24, 24, 24)
    assert (relate["median_tool_calls"], walk["median_tool_calls"]) == (1, 4)
    assert (relate["tool_calls"], walk["tool_calls"]) == (32, 105)
    assert relate["unsupported_clearances"] == walk["unsupported_clearances"] == 0
    tools = {row["arm"]: row["tools"] for path in EVAL.glob("runs-*.jsonl") for row in lines(path)}
    assert tools == {"relate": ["check_model"], "lookup": ["read_card", "read_licence"]}
