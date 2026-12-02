"""Population figures on the lineage graph, all in Cypher: who inherits each licence's terms, what they declare
instead, and how the naming clause is followed."""

from __future__ import annotations

from typing import Any

import relate

from pedigree.checks import FAMILIES, MAX_DEPTH, TRAINED, rows

# Where declared family trees leave the graph, as pedigree/checks.py (BEYOND) reports it for one model.
ENDS = "e.in_snapshot = false OR (NOT EXISTS { (e)-[:DERIVED_FROM]->() } AND NOT e.author IN $families)"


def coverage(conn: relate.Connection) -> dict[str, int]:
    """How many models the graph traces to the families' releases on every branch of their declared family tree."""
    models = int(rows(conn, "MATCH (m:Model) RETURN count(m) AS n")[0]["n"])
    ends = rows(
        conn,
        f"MATCH (e:Model) WHERE {ENDS} "
        "RETURN count(e) AS ends, sum(CASE WHEN e.in_snapshot = false THEN 1 ELSE 0 END) AS not_in_snapshot",
        {"families": FAMILIES},
    )[0]
    below = rows(
        conn,
        f"MATCH (e:Model) WHERE {ENDS} MATCH p = ANY SHORTEST (d:Model)-[:DERIVED_FROM]->{{1,{MAX_DEPTH}}}(e) "
        "RETURN count(DISTINCT d) AS n",
        {"families": FAMILIES},
    )[0]
    end_count, below_count = int(ends["ends"]), int(below["n"])
    missing = int(ends["not_in_snapshot"] or 0)
    return {
        "models": models,
        "traced_on_every_branch": models - end_count - below_count,
        "with_a_branch_beyond_the_graph": below_count,
        "base_models_not_in_snapshot": missing,
        "base_models_outside_the_trees": end_count - missing,
    }


# Models below an ancestor that declares the licence (the ancestor itself excluded).
UNDER = f"""
MATCH (l:Licence {{id: $licence}})<-[:DECLARES]-(a:Model)
MATCH p = ANY SHORTEST (a)<-[:DERIVED_FROM]-{{1,{MAX_DEPTH}}}(m:Model)
WITH DISTINCT m WHERE NOT m.author IN $exclude
"""


def inheritors(conn: relate.Connection, licence: str, exclude: list[str] | None = None) -> int:
    return int(rows(conn, UNDER + "RETURN count(m) AS n", {"licence": licence, "exclude": exclude or []})[0]["n"])


def declared_breakdown(conn: relate.Connection, licence: str, exclude: list[str] | None = None) -> list[dict[str, Any]]:
    """What the models under a licence declare: the same licence, another one, or nothing."""
    return rows(
        conn,
        UNDER + "RETURN coalesce(m.licence, 'none') AS declared, count(m) AS models ORDER BY models DESC, declared",
        {"licence": licence, "exclude": exclude or []},
    )


def naming(conn: relate.Connection, licence: str, prefix: str, exclude: list[str] | None = None) -> dict[str, int]:
    """Among fine-tunes, adapters and merges under the licence: how many names begin with the prefix."""
    pattern = "^" + "[-_ .]*".join(part for part in prefix.lower().split()) + ".*"
    found = rows(
        conn,
        UNDER
        + "MATCH (m)-[d:DERIVED_FROM]->() WHERE d.relation IN $trained WITH DISTINCT m "
        + "RETURN count(m) AS trained, sum(CASE WHEN toLower(m.name) =~ $pattern THEN 1 ELSE 0 END) AS prefixed",
        {"licence": licence, "trained": list(TRAINED), "pattern": pattern, "exclude": exclude or []},
    )[0]
    return {"trained": int(found["trained"]), "prefixed": int(found["prefixed"] or 0)}


def summary(conn: relate.Connection, exclude: list[str] | None = None) -> dict[str, Any]:
    """Every figure, for third-party models: the family owners' own models are left out."""
    licences = [
        r["id"]
        for r in rows(conn, "MATCH (l:Licence)-[:REQUIRES]->(:Obligation {kind: 'naming'}) RETURN DISTINCT l.id AS id")
    ]
    restrictive = [
        r["id"]
        for r in rows(
            conn,
            "MATCH (l:Licence)-[:REQUIRES]->(o:Obligation) WHERE o.kind IN ['naming','use_policy','non_commercial','user_threshold'] "
            "RETURN DISTINCT l.id AS id ORDER BY id",
        )
    ]
    out: dict[str, Any] = {"licences": {}}
    for licence in restrictive:
        out["licences"][licence] = {
            "inheritors": inheritors(conn, licence, exclude),
            "declared": declared_breakdown(conn, licence, exclude),
        }
    prefixes = {
        r["licence"]: r["text"]
        for r in rows(conn, "MATCH (o:Obligation {kind: 'naming'}) RETURN o.licence AS licence, o.text AS text")
    }
    import re

    for licence in licences:
        match = re.search(r'"([^"]+)" at the beginning', prefixes.get(licence, ""))
        if match:
            out["licences"].setdefault(licence, {})["naming"] = {
                "prefix": match.group(1),
                **naming(conn, licence, match.group(1), exclude),
            }
    return out


RESTRICTIVE = ["naming", "use_policy", "non_commercial", "user_threshold"]

# For each third-party model, the licences with restrictive terms it inherits, its own declared licence and its direct
# parents' declared licences. A card that names its licence only in free text (`license:other`) is counted as
# declaring whatever it inherits, on the model and on its parents, so these figures can only be too low.
CARD_AND_PARENTS = f"""
MATCH (l:Licence) WHERE EXISTS {{ (l)-[:REQUIRES]->(o:Obligation) WHERE o.kind IN $kinds }}
MATCH (l)<-[:DECLARES]-(a:Model)
MATCH p = ANY SHORTEST (a)<-[:DERIVED_FROM]-{{1,{MAX_DEPTH}}}(m:Model)
WHERE NOT m.author IN $exclude
WITH DISTINCT m, l.id AS licence
WITH m, collect(licence) AS inherited
OPTIONAL MATCH (m)-[:DERIVED_FROM]->(parent:Model)
WITH m, inherited, [x IN collect(parent.licence) WHERE x IS NOT NULL] AS parents, coalesce(m.licence, 'none') AS own
RETURN count(m) AS inheriting,
  sum(CASE WHEN own <> 'other' AND any(x IN inherited WHERE x <> own) THEN 1 ELSE 0 END) AS not_on_own_card,
  sum(CASE WHEN own <> 'other' AND NOT 'other' IN parents
           AND any(x IN inherited WHERE x <> own AND NOT x IN parents) THEN 1 ELSE 0 END) AS not_on_own_or_parent_cards
"""


def card_and_parents(conn: relate.Connection, exclude: list[str] | None = None) -> dict[str, int]:
    """How many models inherit restrictive terms (naming, use policy, non-commercial, user threshold) from a licence
    that their own card does not declare, and that neither their own card nor any direct parent's card declares."""
    found = rows(conn, CARD_AND_PARENTS, {"kinds": RESTRICTIVE, "exclude": exclude or []})[0]
    return {k: int(found[k] or 0) for k in ("inheriting", "not_on_own_card", "not_on_own_or_parent_cards")}
