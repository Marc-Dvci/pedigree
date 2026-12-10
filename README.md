# Pedigree

**Pedigree tells you which licence terms an open model inherits from the models it was built on, before you or your coding agent download it.**

[![Tests](https://github.com/Marc-Dvci/pedigree/actions/workflows/tests.yml/badge.svg)](https://github.com/Marc-Dvci/pedigree/actions/workflows/tests.yml)
[![Decision core coverage](https://img.shields.io/badge/decision%20core%20coverage-99%25-brightgreen)](#run-it)
[![CodeQL](https://github.com/Marc-Dvci/pedigree/actions/workflows/codeql.yml/badge.svg)](https://github.com/Marc-Dvci/pedigree/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Live page](https://img.shields.io/badge/live-page-1d4ed8)](https://marc-dvci.github.io/pedigree/)

[![Watch the film: Pedigree](docs/film_thumbnail.jpg)](https://www.youtube.com/watch?v=9gUtsmubFvY)

**[Watch the film](https://www.youtube.com/watch?v=9gUtsmubFvY)** · **[Open the live page](https://marc-dvci.github.io/pedigree/)**

I led AI use cases for an internal-audit function, and the first question about any open model was what we were allowed to do with it.

| Live page | Built with | Store | Headline result |
|---|---|---|---|
| [Open it](https://marc-dvci.github.io/pedigree/) (Relate runs in the tab) | Relate by Neo4j 1.4.0: Python, CLI, MCP, WebAssembly | Single file, [`pedigree.rl`](pedigree.rl) | 46,644 of the 69,456 models that inherit restrictive terms do not declare them; 11,133 sit below the non-commercial FLUX.1 [dev] |

Pedigree reads the family trees that model cards declare for the releases of Meta Llama, Google, Qwen, Mistral AI,
DeepSeek, Microsoft, OpenAI, Black Forest Labs and Stability AI, with the Stable Diffusion 1 releases of CompVis and
stable-diffusion-v1-5: 249,684 models from the Hugging Face snapshot of 14 November 2026 and the Hub API, and 58 obligations quoted from
20 licences. Where the graph cannot tell, it says so: a declared licence it holds no terms for, or a base model whose
card is not in the snapshot, is reported as unknown.

[For judges](#for-judges) · [See it work](#see-it-work) · [Use case](#use-case) · [How it uses Relate](#how-it-uses-relate) · [Agents](#agents) · [Results](#results) · [Run it](#run-it) · [Where the data lives](#where-the-data-lives)

## For judges

| Criterion | Where it is answered |
|---|---|
| Relate and connected context | [How it uses Relate](#how-it-uses-relate): inherited terms are a variable-length walk up the family tree in Cypher ([`pedigree/checks.py`](pedigree/checks.py)), over 249,684 models in one `.rl` file; reading the card and its parents' cards still misses an inherited licence for 5,572 models ([Results](#results)) |
| Functionality and completeness | [See it work](#see-it-work), [Run it](#run-it): command line, MCP server, a pre-download hook for coding agents, browser page, Docker images; 70 tests and 11 browser tests |
| Usefulness | [Use case](#use-case), [Results](#results): figures on the pinned Hugging Face snapshot, and the graph checked against its sources |
| Documentation and reproducibility | [Run it](#run-it) needs no keys; `python -m pedigree build --revision <commit>` rebuilds the graph from the pinned snapshot |
| Creativity | Licence clauses as graph nodes that flow down `DERIVED_FROM` edges, checked at the moment an agent is about to download |
| AI and agentic capabilities | [Agents](#agents): a hook that stops a coding agent before a download, MCP tools, a skill, and a comparison with an agent that walks the same cards itself: as accurate on 24 of 24, with a median of 1 tool call where the walk takes 4 |

## See it work

![The page tracing three models: NousResearch/Hermes-3-Llama-3.1-8B with its Llama 3.1 parent; a merge of nine 70B models whose family tree carries Llama 3, 3.1 and 3.3 licence stamps; and Comfy-Org/Qwen-Image-2.1 below a research-only licence](docs/examples.gif)

The page runs Relate 1.4.0 in the browser tab, compiled to WebAssembly, on a slice of the graph: the most downloaded
models under each licence with obligations and the page's examples, with all their ancestors (1,717 models). It runs
the same Cypher as the command line, and a [parity check](web/test/parity.mjs) proves the two give the same answers.

![The pedigree of zerofata/L3.3-GeneticLemonade-Final-v2-70B as a stud-book chart: the model on the left, a fine-tune of a merge of nine 70B models, each with its licence stamp (Llama 3 or Llama 3.3) or a dashed "card not in snapshot" stamp for the five parents the snapshot holds no card for, and their own parents, Llama 3.3 and Llama 3.1, further right](docs/page-pedigree.png)

A merge carries every parent's terms. This one declares `llama3`; its family tree also carries Llama 3.1 and Llama
3.3, whose attribution and naming clauses are worded differently, and its name does not begin with "Llama 3" as the
Llama 3 licence asks. Five of the merge's nine parents have no card in the snapshot; the page names them and stamps
them on the chart.

![The inherited terms of NousResearch/Hermes-3-Llama-3.1-8B: Llama 3.1 from meta-llama/Llama-3.1-8B, with each obligation, its clause and quoted text](docs/page-terms.png)

A term can sit two steps up, behind cards that all agree. Comfy-Org repackages ByteDance's USO; both cards declare
Apache-2.0, and USO is built on FLUX.1 [dev], whose licence allows non-commercial use only:

```text
$ python -m pedigree check Comfy-Org/USO_1.0_Repackaged
Comfy-Org/USO_1.0_Repackaged: declares apache-2.0
  Inherits apache-2.0 from bytedance-research/USO
    path: Comfy-Org/USO_1.0_Repackaged -> bytedance-research/USO
    ...
  Inherits flux-1-dev-non-commercial-license from black-forest-labs/FLUX.1-dev
    path: Comfy-Org/USO_1.0_Repackaged -> bytedance-research/USO -> black-forest-labs/FLUX.1-dev
    non_commercial: clause 2.b: only access, use, Distribute, or create Derivatives of the FLUX.1 [dev] Model or Derivatives for Non-Commercial Purposes
    ...
  Declared terms differ from upstream terms: attribution, non_commercial, notice
  Non-commercial terms upstream: flux-1-dev-non-commercial-license
```

A coding agent about to download a model hears about its pedigree first. The repository's Claude Code hook runs before
every command and file edit:

```text
$ hf download NousResearch/Hermes-3-Llama-3.1-8B
Pedigree: check these inherited licence terms before using the model.

NousResearch/Hermes-3-Llama-3.1-8B: declares llama3
  Inherits llama3.1 from meta-llama/Llama-3.1-8B
    path: NousResearch/Hermes-3-Llama-3.1-8B -> meta-llama/Llama-3.1-8B
    attribution: clause 1.b.i(B): prominently display "Built with Llama" on a related website, user interface, ...
    naming: clause 1.b.i: include "Llama" at the beginning of any such AI model name
    ...
  Declared terms differ from upstream terms: attribution, naming
  Name: llama3.1 clause 1.b.i asks derivative models to begin with 'Llama'
```

## Use case

An open model on Hugging Face is rarely an original. It is a fine-tune of an instruct model, quantised by someone
else, merged with a third model, or a LoRA on an image model. Its card shows one licence. The terms that travel with it
come from every model it was built on: Llama 3.1 asks anyone who distributes a derivative to display "Built with Llama"
and to begin a derived model's name with "Llama"; Gemma's terms carry its prohibited-use policy downstream; Qwen's
research licence allows research and evaluation only; FLUX.1 [dev] allows non-commercial use only; the Stability AI
Community License ends for a licensee whose annual revenue passes USD 1 million.

The engineer adding `from_pretrained("...")` to a product, or the coding agent writing that line, sees the card. On the
snapshot of the Hub this repository holds, 12,035 third-party models inherit Llama 3.1's terms, and 2,515 of them
declare that licence. 4,825 declare none. 11,133 sit below FLUX.1 [dev], and 6,255 of them declare OpenRAIL++-M,
Apache-2.0 or MIT, licences with no non-commercial term.

Pedigree answers one question from the graph, at the moment it matters: **which licence terms does this model inherit,
from which ancestor, by which path, under which clause?**

## How it uses Relate

- **Mode:** single file, [`pedigree.rl`](pedigree.rl).
- **Why this mode:** the lineage graph is built from one pinned commit of the Hub's public model-card snapshot, so it ships as one versioned file that a coding-agent hook, CI or a notebook opens read-only, with nothing to install or run.
- **What the graph models:**

```text
(:Model {id, licence, downloads, in_snapshot})-[:DERIVED_FROM {relation}]->(:Model)   finetune | adapter | merge | quantized
(:Model)-[:DECLARES]->(:Licence {id, name})
(:Licence)-[:REQUIRES]->(:Obligation {kind, clause, text, source})         attribution, naming, notice, use policy,
                                                                           non-commercial, user threshold
(:Snapshot {dataset, revision, rows})
```

## How it works

![Drawn as a stud-book chart: three public sources (the Hub's model-card snapshot, the Hub API for 917 family models the snapshot leaves out, and 58 obligations quoted from 20 licence texts) join into one Relate file, pedigree.rl, with 249,684 models; fixed rules in Cypher decide; the answers branch out to the CLI and CI, the MCP server, the pre-download hook and the browser page](docs/architecture.png)

1. **Lineage.** A model card declares its base models in its metadata, and the Hub tags each one:
   `base_model:finetune:<id>`, `adapter`, `merge` and `quantized`. [`lineage.py`](pedigree/lineage.py) reads those tags from the 914,842 cards of the pinned snapshot,
   resolves ids written with other casing, drops the 1,235 cards that name the model as its own base, and keeps every
   model below the families' own releases. The snapshot leaves out gated repositories, so the 917 family models it
   does not hold come from the Hub API, none created after the snapshot.
2. **Licences.** `license:<id>` gives the declared licence; for `license:other`, the family models' cards give the
   name (`qwen-research`, `mrl`, `flux-1-dev-non-commercial-license`, `stabilityai-ai-community`...). Each licence links
   to the obligations it passes to derivatives, quoted from its text ([`sources/obligations.csv`](sources/obligations.csv)).
3. **One file.** [`build.py`](pedigree/build.py) writes the graph with Relate's Python binding, and `relate clone`
   compacts it into `pedigree.rl`, 19.6 MB.
4. **Checks.** A model's inherited terms are one Cypher statement: `ANY SHORTEST` paths up `DERIVED_FROM` to each
   ancestor, then the ancestor's licence and its obligations, keeping the nearest ancestor for each. The same walk names
   where the declared tree leaves the graph: an ancestor whose card is not in the snapshot, or one outside the traced
   family trees. It reports a declared licence that the terms table does not hold as unknown. A full check
   of one model took 0.95 milliseconds at the median over 26 models, and 2.5 at the slowest
   ([`evidence/timings.json`](evidence/timings.json), `python experiments/timings.py`). Shortest paths matter here: one
   dense family of merges has 426 descendants and far more paths.

```cypher
// Every obligation a model inherits, from its nearest ancestor (pedigree/checks.py)
MATCH p = ANY SHORTEST (m:Model {id: $id})-[:DERIVED_FROM]->{1,30}(a:Model)
MATCH (a)-[:DECLARES]->(l:Licence)-[:REQUIRES]->(o:Obligation)
WITH l, o, a, [n IN nodes(p) | n.id] AS chain ORDER BY size(chain), a.id
RETURN l.id AS licence, o.kind AS kind, collect({ancestor: a.id, chain: chain, clause: o.clause, text: o.text})[0] AS nearest
```

## Agents

| Piece | What the agent gets |
|---|---|
| Pre-download hook ([`.claude/settings.json`](.claude/settings.json)) | Before any Bash command or file edit, [`detect.py`](pedigree/detect.py) reads the command or code for nine download forms (`from_pretrained`, `pipeline`, `hf download`, `huggingface-cli download`, `snapshot_download`, `hf_hub_download`, `vllm serve`, `ollama run hf.co/...`, `-hf`), and returns the inherited terms of each model id it finds to the agent, unknown declared terms included, once per model and session, so the call made after the person agrees goes through; [a real session](examples/agent-session.md) |
| MCP server, `python -m pedigree mcp` ([`.mcp.json`](.mcp.json)) | `check_model`, `find_models`, `get_schema` and a read-only `read_cypher` |
| Agent skill ([`.claude/skills/pedigree/SKILL.md`](.claude/skills/pedigree/SKILL.md), [`AGENTS.md`](AGENTS.md)) | When to check a model, and the rule to quote the clause the tool returns |

**Agent evaluation: the card alone.** Qwen 3.8 Flash answered the same question about 21 real models, three times each: which
licences' terms does this model inherit from the models it was built on? The models were picked by a fixed rule on the
graph of 14 November (under each licence with obligations, the two most downloaded third-party models that declare a
different licence), and the answers were taken from the graph and committed at
[`057ce1b`](https://github.com/Marc-Dvci/pedigree/commit/057ce1b), before the model ran
([`experiments/agent_eval.py`](experiments/agent_eval.py), [`evidence/agent-eval/`](evidence/agent-eval/)). The
graph of 2 December gives the same 21 answers ([`test_sources.py`](tests/test_sources.py)).

| How the model answered | Matches the graph's answer | Median seconds per answer | Output tokens per answer |
|---|---|---|---|
| Reading the model's own Hugging Face card | 27 of 63 | 63 | 9,003 |
| Calling the Pedigree tools on Relate | **63 of 63** | 27 | 766 |

Five of the models carry more than one licence in their family tree, such as a Llama 3.3 quantisation that also
inherits Llama 3.1's terms. Reading the card, the model matched 0 of their 15 graph answers; with the tools, 15 of 15. A
licence written out in full counts as its id when grading (`mistral-research-license` for `mrl`).

This evaluation scores the model against the graph. A second script,
[`experiments/verify_sources.py`](experiments/verify_sources.py), checks the graph against its sources
([`evidence/sources-check.json`](evidence/sources-check.json), 2 December 2026). All 58 quoted obligations appear word
for word in the licence texts at their source URLs. All 34 lineage edges on the paths of the 21 evaluated models match
the models' live Hub cards. The same comparison ran on 500 models drawn at random, with a fixed seed, from every
third-party model that inherits terms: of the 488 edges on their paths whose model is still on the Hub, 481 match its
card today and 7 belong to cards edited after the snapshot; 60 more belong to models removed since.

**Agent evaluation: Relate against a walk over the same cards.** Both arms read the same pinned sources. The Relate
arm calls `check_model`, the tool the agent skill names for this question. The card-walk arm gets two tools over the
same snapshot, `read_card` (a card's licence and base models) and `read_licence` (a licence's quoted clauses, from the
table the graph holds), and walks the family tree one card at a time. The 24 cases are third-party models no earlier
test used, six per kind (one hop; several hops or parents; conflicting declarations; terms missing from the sources), drawn with a fixed
seed from the 31,863 candidates of 32,671 whose family tree stays inside the traced trees
([`eval_v2_cases.py`](experiments/eval_v2_cases.py)). The expected answers come from
[`card_walk.py`](experiments/card_walk.py), which imports no Pedigree code, checked against the raw tags of every
ancestor ([`eval_v2_labels.py`](experiments/eval_v2_labels.py)). An answer is exact when it names every inherited
licence with its clauses and an ancestor that declares it, and every place where the sources stop; it is graded on what
the pinned sources say, not on legal clearance. qwen4-max answered each case once per arm
([`agent_eval_v2.py`](experiments/agent_eval_v2.py), [every answer, per case](evidence/agent-eval-v2/RESULTS.md)).

| Arm | Tools | Exact answers | Models wrongly cleared | Median tool calls | Tool calls in all |
|---|---|---|---|---|---|
| Relate | `check_model` | **24 of 24** | 0 | **1** | **32** |
| Card walk | `read_card`, `read_licence` | 24 of 24 | 0 | 4 | 105 |

The two arms were equally accurate, and neither cleared a model. The Relate arm answered 19 of the 24 cases in one
call, including all twelve cases with several hops or parents and with conflicting declarations; the card walk read one
card or licence per call, 3 to 8 calls on those twelve. Where a model's tree leaves the traced trees, `check_model` names the base model where it
leaves ([Results](#results)), and that card is the next one to read.

## Results

Figures on the pinned snapshot, for third-party models (the families' own releases are left out). They are in
[`evidence/stats.json`](evidence/stats.json), computed in Cypher by [`stats.py`](pedigree/stats.py) in 3.1 seconds
(`python experiments/population.py`).

### What the card misses

69,456 third-party models inherit naming, use-policy, non-commercial or user-threshold terms. For 46,644 of them, the
card declares no licence or another one. Reading the cards of the direct parents as well still misses an inherited
licence for 5,572: it sits two or more steps up, or behind a second merge parent. Both counts treat a card that names its
licence only in free text (`license:other`) as declaring it.

### Who inherits which terms

| Licence | Models that inherit its terms | Declare the same licence | Declare another | Declare none |
|---|---|---|---|---|
| Gemma | 18,201 | 4,435 | 6,616 | 7,150 |
| Llama 3.1 | 12,035 | 2,515 | 4,695 | 4,825 |
| Llama 3.2 | 8,598 | 2,415 | 2,490 | 3,693 |
| Llama 3 | 4,335 | 1,857 | 1,231 | 1,247 |
| CreativeML Open RAIL++-M | 3,202 | 2,441 | 601 | 160 |
| CC BY-NC 4.0 | 1,314 | 425 | 400 | 489 |
| Llama 3.3 | 1,295 | 589 | 241 | 465 |
| CreativeML Open RAIL-M | 783 | 464 | 253 | 66 |

FLUX.1 [dev] allows non-commercial use only, and the Hub tags its licence `other`, with the name in the card. 11,133
third-party models sit below it: 5,722 declare OpenRAIL++-M, 374 Apache-2.0 and 159 MIT, licences with no non-commercial
term; 3,663 name a licence in the card only, 717 declare none, and 498 declare other licences.

The naming clause of Llama 3.1, 3.2 and 3.3 asks a derivative model to begin its name with "Llama". Among third-party
fine-tunes, adapters and merges, 4,662 of 10,363 under Llama 3.1 do, 4,066 of 7,338 under Llama 3.2, and 465 of 1,006
under Llama 3.3.

Research-only and non-commercial terms travel too: 6,363 models sit below a model under the Qwen Research License, 804
below the FLUX Non-Commercial License of FLUX.2, 758 below the Mistral AI Research License, 222 below CC BY-NC-SA 4.0
and 16 below the Mistral AI Non-Production License. 329 sit below the Stability AI Community License.

The graph traces 241,439 of its 249,684 models to a family release on every branch of their declared tree. For 6,719
others, the check names the base model where a branch leaves the graph: one of 1,124 that cards name but the snapshot
holds no card for, or one of 402 outside the traced family trees. Those 1,526 base models are the rest of the 249,684.

> [!IMPORTANT]
> What is real: every model, lineage edge and licence tag comes from the Hugging Face Hub, as the model cards declare
> them, through the
> `librarian-bots/model_cards_with_metadata` snapshot at commit `be6e076` (914,842 model cards, 14 November 2026) and,
> for the 917 family models that the snapshot leaves out, the Hub API. The obligations quote the licence texts, each
> with its source ([`sources/obligations.csv`](sources/obligations.csv)).

## Run it

> [!TIP]
> Nothing to install: the [live page](https://marc-dvci.github.io/pedigree/), or a ready environment in your browser:
> [![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/Marc-Dvci/pedigree?quickstart=1)

### Setup and run

Python 3.12. No keys.

```sh
python -m venv .venv
. .venv/Scripts/activate          # Linux, macOS: . .venv/bin/activate; PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pedigree check NousResearch/Hermes-3-Llama-3.1-8B
python -m pedigree check Comfy-Org/Qwen-Image-2.1 --json
python -m http.server 8080 --directory web         # the browser page, http://localhost:8080
```

**One-minute check.** Each command's last line should read as its comment says:

```sh
python -m pedigree check NousResearch/Hermes-3-Llama-3.1-8B    # Name: llama3.1 clause 1.b.i asks derivative models to begin with 'Llama'
python -m pedigree check Comfy-Org/USO_1.0_Repackaged          # Non-commercial terms upstream: flux-1-dev-non-commercial-license
python -m pedigree check neo4j/text2cypher-gemma-2-9b-it-finetuned-2024v1   # use_policy: clause 3.1, 3.2: include the use restrictions ...
```

The last one is Neo4j's own Text2Cypher model: it declares Gemma, the licence it inherits, so no term is flagged.

With Docker: `docker compose up web` serves the page at http://localhost:8080, and
`docker compose run --rm cli check <model id>` checks a model.

In Claude Code, the repository's [`.mcp.json`](.mcp.json) offers the `pedigree` MCP server and
[`.claude/settings.json`](.claude/settings.json) installs the pre-download hook.

The Relate CLI, version 1.4.0 like the Python package ([install](https://relatedb.ai/docs/get-started/install/)), opens the graph directly:

```sh
relate --read-only --database pedigree.rl "MATCH (m:Model)-[:DECLARES]->(l:Licence) RETURN l.id, count(m) ORDER BY count(m) DESC LIMIT 10"
relate serve --mcp stdio --database pedigree.rl --read-only      # Relate's own MCP server on the graph
```

To rebuild the graph from the pinned snapshot (about 85 MB of the snapshot's lineage columns are read; the card text is
never downloaded): `pip install -r requirements-build.txt`, then
`python -m pedigree build --revision be6e07669ad32d67b5b0859cf45dd16493fed4b3`, or any later commit of the snapshot.
With the Relate CLI on the path, the build ends with `relate clone`, which compacts the file to 19.6 MB.
`python experiments/population.py` then writes the population figures and the page's slice, and
`python experiments/verify_sources.py` checks the quotes and the lineage against the live sources.

Tests: `pip install -r requirements-dev.txt`, then `python -m pytest --cov`. 70 tests run in a new random
order each time; they cover 99% of the decision core's lines and 96% of its branches.
`cd web && npm ci && node test/parity.mjs` checks the browser code against the command line, 17 of 17 models.
`python -m playwright install chromium`, then `python -m pytest -m e2e` drives the page in Chromium: 11 tests, including
an axe-core scan with no serious accessibility violation.

## What it will not do

- Decide for anyone. A finding is a term to review: it names the clause, quotes it and links to the licence text; the
  wording is "declared terms differ from upstream terms", and reading the licence stays with the person.
- Claim what it cannot see. A declared licence named only in the card (`license:other`), or one the terms table does
  not hold, is reported as "declared terms unknown", with every upstream term listed to compare. An ancestor whose card
  is not in the snapshot, or one outside the traced family trees, is named as the place where the lineage is unknown.
- Download anything. The hook reads the command or the code an agent is about to run, and the graph is a local file.

## Claims

| Claim | Code | Test |
|---|---|---|
| A fine-tune inherits every obligation of its ancestors' licences, from the nearest ancestor, with the path | [`checks.py`](pedigree/checks.py) | [`test_checks.py`](tests/test_checks.py) |
| A declared licence differs only where its wording differs (Llama 3 under Llama 3.1: attribution and naming) | [`checks.py`](pedigree/checks.py) | [`test_checks.py`](tests/test_checks.py) |
| A merge inherits from every parent; a quantisation inherits but is not a newly trained model | [`checks.py`](pedigree/checks.py) | [`test_checks.py`](tests/test_checks.py) |
| A licence named only in the card, or one the terms table does not hold, leaves the declared terms unknown, and the hook reports it | [`checks.py`](pedigree/checks.py), [`cli.py`](pedigree/cli.py) | [`test_checks.py`](tests/test_checks.py) |
| The check names where the declared tree leaves the graph; 241,439 of 249,684 models are traced on every branch | [`checks.py`](pedigree/checks.py), [`stats.py`](pedigree/stats.py) | [`test_checks.py`](tests/test_checks.py), [`test_sources.py`](tests/test_sources.py) |
| For 46,644 of 69,456 models that inherit restrictive terms the card declares no licence or another one; for 5,572 neither the card nor a parent's card declares it | [`stats.py`](pedigree/stats.py) | [`test_sources.py`](tests/test_sources.py) |
| A non-commercial FLUX.1 [dev] term two steps up is found behind two Apache-2.0 cards | [`checks.py`](pedigree/checks.py) | [`test_sources.py`](tests/test_sources.py) |
| All 58 quotes are found word for word in their licence texts; all 34 lineage edges of the evaluated models, and 481 of the 488 edges of 500 random models still on the Hub, match the live cards | [`verify_sources.py`](experiments/verify_sources.py) | [`test_sources.py`](tests/test_sources.py) |
| The hook finds model ids in nine download forms, and an id held in a constant that a loader is given | [`detect.py`](pedigree/detect.py) | [`test_detect.py`](tests/test_detect.py) |
| Lineage handles renamed ids, case, self-loops and merges | [`lineage.py`](pedigree/lineage.py) | [`test_lineage.py`](tests/test_lineage.py) |
| On 24 cases inside the traced trees, an agent with `check_model` was as accurate as one walking the same cards, with a median of 1 tool call per case against 4 (qwen4-max) | [`agent_eval_v2.py`](experiments/agent_eval_v2.py), [`card_walk.py`](experiments/card_walk.py) | [`test_eval_claims.py`](tests/test_eval_claims.py) |
| Every case stays inside the traced trees, and no earlier test used it | [`eval_v2_cases.py`](experiments/eval_v2_cases.py) | [`test_eval_claims.py`](tests/test_eval_claims.py) |
| The browser page gives the command line's answers | [`web/js/pedigree.js`](web/js/pedigree.js) | [`parity.mjs`](web/test/parity.mjs), [`test_web_parity.py`](tests/test_web_parity.py) |
| Every part of the page answers in a real browser, with no serious accessibility violation | [`web/js/app.js`](web/js/app.js) | [`test_page.py`](tests/test_page.py) |

## Where the data lives

| Path | What it holds |
|---|---|
| [`pedigree.rl`](pedigree.rl) | **The persistent Relate store**: one file with every model, its lineage, licences and obligations |
| [`sources/`](sources/) | The obligations table with clause references and sources, and the licence names behind `license:other` |
| [`evidence/`](evidence/) | Population and coverage figures, timings, the two agent evaluations and the check against the sources |
| [`web/data/`](web/data/) | The slice of the graph the browser page loads |

## License

[MIT](LICENSE). The obligations table quotes short passages of each licence it lists, with a link to the full text.
