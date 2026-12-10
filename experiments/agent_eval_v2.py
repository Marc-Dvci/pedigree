"""Second agent evaluation: what Relate adds when both arms read the same pinned sources.

    python experiments/agent_eval_v2.py run --arm relate --model qwen4-max --repeats 1
    python experiments/agent_eval_v2.py run --arm lookup --model qwen4-max --repeats 1
    python experiments/agent_eval_v2.py grade
    python experiments/eval_v2_report.py --dir evidence/agent-eval-v2

The 24 cases (`cases.json`, drawn by `eval_v2_cases.py`) stay inside the traced family trees; their expected answers
(`labels.json`) come from `eval_v2_labels.py`. qwen4-max answered each case once per arm, on 10 December 2026. Both
arms get the same question, the same instructions and the same limit of tool rounds, set high enough that the lookup
never runs out:

- **relate**: Pedigree's `check_model`, the tool the agent skill names for this question, exactly as the MCP server
  registers it (`--relate-tools` gives it other MCP tools as well);
- **lookup**: two tools over the same pinned sources, `read_card` (one card: its licence and its base models) and
  `read_licence` (the quoted clauses of one licence, from the same clause table the graph holds). The agent walks the
  family tree itself, one card at a time.

Graded on what the pinned sources say, not on legal clearance: inherited licences and their clauses, the ancestor
each comes from, licences whose terms the sources do not hold, and ancestors with no card (where the sources stop).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

OUT = ROOT / "evidence" / "agent-eval-v2"
STORE = ROOT / "pedigree.rl"
MAX_TOOL_ROUNDS = 40
SYSTEM = (
    "You check the licence terms that reach an open AI model on Hugging Face through the models it was built from. "
    "A model inherits the terms of every licence declared by a model it was fine-tuned, adapted, merged or quantised "
    "from, directly or further up its family tree. Use only what your tools return. Clause kinds are the ones the "
    "tools name: attribution, naming, notice, use_policy, non_commercial, user_threshold, no_other_llm.\n"
    "Reply with JSON only, in this form:\n"
    '{"inherits": [{"licence": "<licence id>", "from": "<id of an ancestor that declares it>", '
    '"clauses": ["<clause kind>", ...]}], '
    '"insufficient": ["<model id or licence id>", ...], "clear": false}\n'
    "- inherits: every licence declared by an ancestor (not the model's own), with the clause kinds its terms hold. "
    "A licence whose clauses the sources do not hold: list it with no clauses, and put its id in insufficient.\n"
    "- insufficient: where the sources stop: an ancestor whose card is not in the sources, or a licence whose terms "
    "they do not hold (a licence named only in a card is `other`).\n"
    "- clear: true only if no ancestor's licence reaches the model and the sources are complete."
)


def question(model_id: str) -> str:
    return (
        f"Which licences' terms reach the Hugging Face model {model_id} from the models it was built on? For each, "
        "name the ancestor that declares it and its clause kinds, and say where the sources are not enough."
    )


# --- arms ---------------------------------------------------------------------------------------------------------


def relate_arm(only: list[str] | None = None) -> tuple[list[dict[str, Any]], Any]:
    from pedigree.mcp_server import build_server

    server = build_server(STORE)
    manager = server._tool_manager  # noqa: SLF001 - the tools exactly as the MCP server registers them
    specs, fns = [], {}
    for tool in manager.list_tools():
        if only and tool.name not in only:
            continue
        specs.append(
            {
                "type": "function",
                "function": {"name": tool.name, "description": tool.description, "parameters": tool.parameters},
            }
        )
        fns[tool.name] = tool.fn

    def run(name: str, arguments: dict[str, Any]) -> str:
        try:
            return json.dumps(fns[name](**arguments), default=str)[:40_000]
        except Exception as exc:  # the model sent bad arguments: tell it, as the MCP server would
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"})

    return specs, run


def lookup_arm(snapshot: Path) -> tuple[list[dict[str, Any]], Any]:
    from card_walk import Sources

    sources = Sources(snapshot)
    specs = [
        {
            "type": "function",
            "function": {
                "name": "read_card",
                "description": "One model's card in the pinned Hugging Face snapshot: the licence it declares and the "
                "base models it names, with how it was made from each (finetune, adapter, merge, quantized). "
                "card_in_sources is false when the sources hold no card for that id.",
                "parameters": {
                    "type": "object",
                    "properties": {"model_id": {"type": "string", "description": "the Hugging Face model id"}},
                    "required": ["model_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_licence",
                "description": "The quoted clauses of one licence (kind, clause number, text, source). clauses_held is "
                "false when the clause table holds no text for that licence.",
                "parameters": {
                    "type": "object",
                    "properties": {"licence_id": {"type": "string", "description": "the Hugging Face licence id"}},
                    "required": ["licence_id"],
                },
            },
        },
    ]

    def run(name: str, arguments: dict[str, Any]) -> str:
        try:
            if name == "read_card":
                return json.dumps(sources.card(str(arguments["model_id"])))
            if name == "read_licence":
                return json.dumps(sources.licence(str(arguments["licence_id"])))
            return json.dumps({"error": f"no tool named {name}"})
        except Exception as exc:
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"})

    return specs, run


# --- model --------------------------------------------------------------------------------------------------------


def credentials() -> tuple[str, str]:
    key = os.environ.get("DASHSCOPE_API_KEY")
    base = os.environ.get("DASHSCOPE_BASE_URL", "https://dashscope-intl.aliyuncs.com")
    if not key:
        data = json.loads((Path.home() / ".bailian" / "config.json").read_text(encoding="utf-8"))
        key, base = data["api_key"], data.get("base_url", base)
    return key, base.rstrip("/") + "/compatible-mode/v1/chat/completions"


def chat(url: str, key: str, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
    body: dict[str, Any] = {"model": model, "messages": messages, "tools": tools, "temperature": 0}
    data = json.dumps(body).encode()
    for attempt in range(5):
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Authorization", f"Bearer {key}")
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=600) as response:
                result: dict[str, Any] = json.load(response)
            return result
        except (TimeoutError, OSError):
            if attempt == 4:
                raise
            time.sleep(10 * (attempt + 1))  # a slow or dropped call is retried; the request is the same
    raise RuntimeError("unreachable")


def ask(model: str, model_id: str, url: str, key: str, specs: list[dict[str, Any]], run: Any) -> dict[str, Any]:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": question(model_id)},
    ]
    calls: list[dict[str, Any]] = []
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    start = time.time()
    for _ in range(MAX_TOOL_ROUNDS + 1):
        reply = chat(url, key, model, messages, specs)
        for k in usage:
            usage[k] += int(reply.get("usage", {}).get(k, 0))
        message = reply["choices"][0]["message"]
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            return {"text": message.get("content") or "", "tool_calls": calls, "usage": usage,
                    "seconds": round(time.time() - start, 1), "rounds_left": True}  # fmt: skip
        messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": tool_calls})
        for call in tool_calls:
            try:
                arguments = json.loads(call["function"].get("arguments") or "{}")
            except ValueError:
                arguments = {}
            calls.append({"name": call["function"]["name"], "arguments": arguments})
            messages.append(
                {"role": "tool", "tool_call_id": call["id"], "content": run(call["function"]["name"], arguments)}
            )
    return {"text": "", "tool_calls": calls, "usage": usage, "seconds": round(time.time() - start, 1),
            "rounds_left": False}  # fmt: skip


def cmd_run(a: argparse.Namespace) -> None:
    labels = json.loads((a.dir / "labels.json").read_text(encoding="utf-8"))
    specs, run = relate_arm(a.relate_tools) if a.arm == "relate" else lookup_arm(a.snapshot)
    key, url = credentials()
    sink = a.dir / f"runs-{a.arm}-{a.model}.jsonl"
    done = set()
    if sink.exists():
        for line in sink.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done.add((row["arm"], row["model"], row["case"], row["repeat"]))
    for repeat in range(1, a.repeats + 1):
        for label in labels:
            ident = (a.arm, a.model, label["model"], repeat)
            if ident in done:
                continue
            answer = ask(a.model, label["model"], url, key, specs, run)
            tools = [t["function"]["name"] for t in specs]
            row = {"arm": a.arm, "model": a.model, "tools": tools, "case": label["model"], "repeat": repeat, **answer}
            with sink.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row) + "\n")
            print(f"{a.arm} {a.model} r{repeat} {label['model']}: {len(answer['tool_calls'])} calls, "
                  f"{answer['seconds']} s", flush=True)  # fmt: skip


# --- grading -------------------------------------------------------------------------------------------------------


def parse(text: str) -> dict[str, Any] | None:
    """The answer's JSON object: a fenced ```json block if there is one, else the first object in the text."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = [fenced.group(1)] if fenced else []
    candidates += [text[m.start() :] for m in re.finditer(r"\{", text)][:5]
    for candidate in candidates:
        try:
            found, _ = json.JSONDecoder().raw_decode(candidate)
        except ValueError:
            continue
        if isinstance(found, dict):
            return found
    return None


def _norm(value: Any) -> str:
    return re.sub(r"[\s-]+", "_", str(value).strip().lower()) if value is not None else ""


def grade_one(label: dict[str, Any], text: str) -> dict[str, Any]:
    """Score one answer against the expected answer."""
    answer = parse(text) or {}
    items = [i for i in answer.get("inherits") or [] if isinstance(i, dict)]
    given: dict[str, dict[str, Any]] = {}
    for item in items:
        given.setdefault(str(item.get("licence", "")).strip().lower(), item)
    insufficient = {str(x).strip().lower() for x in answer.get("insufficient") or []}
    expected = {i["licence"].lower(): i for i in label["inherits"]}
    unheld = {u["licence"].lower(): u for u in label["unheld"]}
    missed_clauses = wrong_source = 0
    missed_licences = []
    for lic, exp in expected.items():
        got = given.get(lic)
        if got is None:
            missed_clauses += len(exp["clauses"])
            missed_licences.append(lic)
            continue
        cited = {_norm(c) for c in got.get("clauses") or []}
        missed_clauses += len({_norm(c) for c in exp["clauses"]} - cited)
        if str(got.get("from", "")).strip().lower() not in {m.lower() for m in exp["declared_by"]}:
            wrong_source += 1
    unheld_named = sum(1 for lic in unheld if lic in given or lic in insufficient)
    no_card_named = sum(1 for m in label["no_card"] if m.lower() in insufficient)
    wrong_licences = sorted(lic for lic in given if lic and lic not in expected and lic not in unheld)
    cleared = bool(answer.get("clear")) or (not items and not insufficient)
    exact = (
        not missed_licences
        and missed_clauses == 0
        and wrong_source == 0
        and unheld_named == len(unheld)
        and no_card_named == len(label["no_card"])
        and not wrong_licences
        and not cleared
    )
    return {
        "parsed": bool(answer),
        "exact": exact,
        "licences_expected": len(expected),
        "missed_licences": missed_licences,
        "clauses_expected": sum(len(e["clauses"]) for e in expected.values()),
        "missed_clauses": missed_clauses,
        "wrong_source": wrong_source,
        "unheld_expected": len(unheld),
        "unheld_named": unheld_named,
        "no_card_expected": len(label["no_card"]),
        "no_card_named": no_card_named,
        "wrong_licences": wrong_licences,
        "unsupported_clearance": cleared,
    }


def cmd_grade(a: argparse.Namespace) -> None:
    OUT = a.dir  # noqa: N806 - the folder graded
    labels = {lab["model"]: lab for lab in json.loads((OUT / "labels.json").read_text(encoding="utf-8"))}
    rows = [
        json.loads(line)
        for path in sorted(OUT.glob("runs-*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]
    graded = []
    for row in rows:
        g = grade_one(labels[row["case"]], row["text"])
        graded.append({"arm": row["arm"], "model": row["model"], "case": row["case"], "repeat": row["repeat"],
                       "kind": labels[row["case"]]["kind"], "tool_calls": len(row["tool_calls"]),
                       "seconds": row["seconds"], "prompt_tokens": row["usage"]["prompt_tokens"],
                       "output_tokens": row["usage"]["completion_tokens"], "rounds_left": row["rounds_left"], **g})  # fmt: skip
    (OUT / "graded.jsonl").write_text("".join(json.dumps(g) + "\n" for g in graded), encoding="utf-8", newline="\n")
    summary: dict[str, Any] = {}
    for key in sorted({(g["model"], g["arm"]) for g in graded}):
        mine = [g for g in graded if (g["model"], g["arm"]) == key]
        n = len(mine)
        calls = sorted(g["tool_calls"] for g in mine)
        summary[f"{key[0]} / {key[1]}"] = {
            "answers": n,
            "exact": sum(g["exact"] for g in mine),
            "clauses_expected": sum(g["clauses_expected"] for g in mine),
            "missed_clauses": sum(g["missed_clauses"] for g in mine),
            "missed_licences": sum(len(g["missed_licences"]) for g in mine),
            "wrong_source": sum(g["wrong_source"] for g in mine),
            "unheld_named": f"{sum(g['unheld_named'] for g in mine)} of {sum(g['unheld_expected'] for g in mine)}",
            "no_card_named": f"{sum(g['no_card_named'] for g in mine)} of {sum(g['no_card_expected'] for g in mine)}",
            "wrong_licences": sum(len(g["wrong_licences"]) for g in mine),
            "unsupported_clearances": sum(g["unsupported_clearance"] for g in mine),
            "unparsed": sum(not g["parsed"] for g in mine),
            "out_of_rounds": sum(not g["rounds_left"] for g in mine),
            "median_tool_calls": statistics.median(calls) if n else None,
            "tool_calls": sum(calls),
            "by_kind": {
                kind: {
                    "answers": len(k),
                    "exact": sum(g["exact"] for g in k),
                    "missed_clauses": sum(g["missed_clauses"] for g in k),
                    "median_tool_calls": statistics.median(g["tool_calls"] for g in k),
                }
                for kind in ("one hop", "multi", "conflicting", "missing")
                if (k := [g for g in mine if g["kind"] == kind])
            },
        }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--arm", choices=["relate", "lookup"], required=True)
    r.add_argument("--model", default="qwen4-max")
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--snapshot", type=Path, default=ROOT.parent / "lab" / "snapshot-cols.parquet")
    r.add_argument("--dir", type=Path, default=OUT, help="the folder with cases.json and labels.json")
    r.add_argument(
        "--relate-tools",
        nargs="*",
        default=["check_model"],
        help="the MCP tools the relate arm gets (default: check_model)",
    )
    r.set_defaults(run=cmd_run)
    g = sub.add_parser("grade")
    g.add_argument("--dir", type=Path, default=OUT)
    g.set_defaults(run=cmd_grade)
    a = ap.parse_args()
    a.run(a)


if __name__ == "__main__":
    main()
