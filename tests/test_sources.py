"""The graph against its sources, as recorded by experiments/verify_sources.py in evidence/sources-check.json, and the
population figures of evidence/stats.json against the committed graph."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import relate

from pedigree import checks, stats
from pedigree.build import licence_of
from pedigree.lineage import Model

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def graph() -> Iterator[Any]:
    conn = relate.connect(str(ROOT / "pedigree.rl"), read_only=True)
    yield conn
    conn.close()


def recorded(name: str) -> Any:
    return json.loads((ROOT / "evidence" / name).read_text(encoding="utf-8"))


def test_every_quoted_obligation_is_found_word_for_word_in_its_licence_text() -> None:
    result = recorded("sources-check.json")["quotes"]
    with (ROOT / "sources" / "obligations.csv").open(encoding="utf-8", newline="") as handle:
        table = list(csv.DictReader(handle))
    assert result["obligations"] == len(table) == 58
    assert len({row["licence"] for row in table}) == 20
    assert result["found"] == 58 and result["missing"] == []
    assert {s["url"] for s in result["sources"]} == {row["source"] for row in table}


def test_every_lineage_edge_on_the_evaluation_models_paths_matches_the_live_hub_card() -> None:
    result = recorded("sources-check.json")["lineage"]
    assert result["models"] == 21
    assert result["match"] == result["edges"] == 34
    assert result["differ"] == [] and result["removed_since_snapshot"] == []


def test_the_lineage_edges_of_500_random_models_match_the_live_cards_still_on_the_hub() -> None:
    result = recorded("sources-check.json")["lineage_sample"]
    removed, differ = len(result["removed_since_snapshot"]), len(result["differ"])
    assert (result["models"], result["seed"], result["edges"]) == (500, 2026, 548)
    assert (result["match"], differ, removed) == (481, 7, 60)
    assert result["match"] + differ + removed == result["edges"]


def test_the_random_sample_is_the_one_the_seed_draws_from_the_committed_graph(graph: Any) -> None:
    import sys

    sys.path.insert(0, str(ROOT / "experiments"))
    import verify_sources

    result = recorded("sources-check.json")["lineage_sample"]
    edges = verify_sources.path_edges(graph, verify_sources.sample_models(graph))
    assert len(edges) == result["edges"]
    found = {(e["child"], e["parent"]) for e in result["differ"] + result["removed_since_snapshot"]}
    assert found <= set(edges)


def test_the_coverage_figures_are_those_of_the_committed_graph(graph: Any) -> None:
    coverage = recorded("stats.json")["coverage"]
    assert stats.coverage(graph) == coverage
    assert (coverage["models"], coverage["traced_on_every_branch"]) == (249_684, 241_439)


def test_most_inheritors_of_restrictive_terms_do_not_declare_them_and_some_sit_beyond_the_parents(graph: Any) -> None:
    figures = recorded("stats.json")["card_and_parents"]
    assert stats.card_and_parents(graph, exclude=checks.FAMILIES) == figures
    assert figures == {"inheriting": 69_456, "not_on_own_card": 46_644, "not_on_own_or_parent_cards": 5_572}


def test_the_population_figures_are_those_of_the_committed_graph(graph: Any) -> None:
    figures = recorded("stats.json")["licences"]
    assert stats.summary(graph, exclude=checks.FAMILIES)["licences"] == figures
    flux = {d["declared"]: d["models"] for d in figures["flux-1-dev-non-commercial-license"]["declared"]}
    assert figures["flux-1-dev-non-commercial-license"]["inheritors"] == 11_133
    assert (flux["openrail++"], flux["apache-2.0"], flux["mit"]) == (5_722, 374, 159)
    llama = {d["declared"]: d["models"] for d in figures["llama3.1"]["declared"]}
    assert (figures["llama3.1"]["inheritors"], llama["llama3.1"]) == (12_035, 2_515)


def test_a_non_commercial_term_two_steps_up_is_found_behind_two_apache_cards(graph: Any) -> None:
    result = checks.check(graph, "Comfy-Org/USO_1.0_Repackaged")
    assert result["declared"] == "apache-2.0"
    flux = [i for i in result["inherited"] if i["licence"] == "flux-1-dev-non-commercial-license"]
    assert {i["kind"] for i in flux} == {"non_commercial", "notice", "attribution"}
    assert flux[0]["nearest"]["chain"] == [
        "Comfy-Org/USO_1.0_Repackaged",
        "bytedance-research/USO",
        "black-forest-labs/FLUX.1-dev",
    ]
    assert checks.model(graph, "bytedance-research/USO")["licence"] == "apache-2.0"
    assert ["flux-1-dev-non-commercial-license", "non_commercial"] in [
        [d["licence"], d["kind"]] for d in result["differs"]
    ]


def test_neo4j_text2cypher_declares_the_licence_it_inherits(graph: Any) -> None:
    result = checks.check(graph, "neo4j/text2cypher-gemma-2-9b-it-finetuned-2024v1")
    assert result["declared"] == "gemma" and result["declared_terms"] == "compared"
    assert {(i["licence"], i["kind"]) for i in result["inherited"]} == {("gemma", "notice"), ("gemma", "use_policy")}
    assert result["differs"] == []


def test_the_agent_evaluations_frozen_answers_are_still_the_graphs_answers(graph: Any) -> None:
    questions = recorded("agent-eval/questions.json")
    assert len(questions) == 21
    for q in questions:
        result = checks.check(graph, q["id"])
        assert (result["upstream_licences"], result["declared"]) == (q["answer"], q["declared"]), q["id"]


def test_the_three_names_of_the_stability_ai_community_license_are_one_licence() -> None:
    for name in ("stabilityai-ai-community", "stability-ai-community", "stable-audio-community"):
        model = Model(id=f"stabilityai/{name}", licence="other")
        assert licence_of(model, {model.id: name}) == "stabilityai-ai-community"
