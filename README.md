# Floor Plan Investigation Agent

**An event-driven AI investigation prototype combining deterministic geometry, selective LLM reasoning and evidence-grounded human-review recommendations.**

When a detailed floor plan differs from its preliminary revision, a geometric algorithm can identify the changes — but it cannot decide whether those changes reflect the physical property. This project investigates that gap using structured observations, adaptive evidence retrieval and explicit completion criteria.

> Research prototype: all floor plans and observations are synthetic. Photo observations are text surrogates, not image inputs. No real-world computer-vision accuracy or production reliability is claimed.

![Preliminary and detailed floor plans](docs/figures/floor-plan-comparison.svg)

## Highlights

- Shapely-based detection of room splits, merges, reshapes and wall/door changes.
- Evidence-grounded, per-discrepancy assessments: confirmed, contradicted or unknown.
- Semantic discovery of evidence outside the original spatial region.
- Deterministic investigation backlog, bounded batches, partial-response validation and request limits.
- Selective autonomy: direct assessment for small evidence stores; adaptive investigation for larger stores.
- Persistent SQLite event queue, duplicate-publication protection, explicit recovery and auditable reports.
- Reproducible evaluation methods and historical comparisons of successive architectures.

## Final architecture

![Final V4.1 architecture](docs/figures/final-architecture.svg)

The application owns geometry, retrieval, execution state and status aggregation. The LLM interprets observations and discovers semantic references to additional evidence. The worker never edits a plan, and changes remain subject to human review.

See [architecture and design decisions](docs/architecture.md) for implementation details.

## Example: following evidence beyond the changed region

A new partition divides a living room into two rooms. Local observations confirm the partition but cannot verify the doorway because furniture blocks the view. One observation refers to a separate inspection note stored in the kitchen. The agent extracts that reference, Python retrieves the note, and the next assessment confirms the doorway.

![Remote clue scenario](docs/figures/remote-clue.svg)

![Measured successful adaptive execution](docs/figures/remote-clue-trace.svg)

The standalone V4.1 adaptive run completed in **2 API requests, 1,762 input tokens and 9.63 seconds**. The spatial query and inspection were local Python operations, not separate model calls.

## Evaluation results

![Final evaluation results](docs/figures/final-results.svg)

The default `small_context_v41` strategy produced **32/33 correct classifications** across the final development, evidence-volume and geometry-validation experiments. All 33 submitted a conclusion; no execution failures or incorrect approvals/rejections were observed. Evidence exposure recall was 100% on all 28 runs with nonempty gold labels.

| Dataset | Correct | Mean input tokens | Mean requests | Mean latency |
| --- | ---: | ---: | ---: | ---: |
| Development (6 cases × 3) | 18/18 | 632 | 1.00 | 3.35 s |
| Scale (6 cases × 2 volumes) | 11/12 | 910 | 1.08 | 5.28 s |
| Additional geometry (3 cases) | 3/3 | 551 | 1.00 | 3.37 s |

![Input token consumption with 100 distractors](docs/figures/scale-100-tokens.svg)

With 100 irrelevant records, V4.1 averaged approximately **1,188 input tokens**, versus **14,082** for the historical all-context baseline: **91.6% fewer input tokens**. V4.1 correctly classified 5/6 cases at that volume; one failure was an incorrect abstention after all relevant evidence had been retrieved.

These are nine underlying hand-authored scenarios, with repeated runs and noise variants, **not 33 independent cases**. Historical methods were measured in successive experiments rather than one controlled simultaneous comparison. Token consumption is not a direct measure of billing or latency. Evidence recall measures exposure of labeled observations, not semantic understanding.

Read the [evaluation report](docs/evaluation.md) for the failure analysis, methodology and commands.

## Engineering evolution

![Architecture evolution](docs/figures/architecture-evolution.svg)

![Development classification accuracy](docs/figures/development-accuracy.svg)

The original autonomous loop worked but consumed many requests and sometimes stopped before submitting a conclusion. Budget awareness improved termination. Compact state and hybrid routing reduced input tokens but exposed premature stopping. Obligation-driven investigation then made coverage and follow-up explicit; V4.1 corrected a validation problem that discarded valid leads with incomplete responses.

All previous evaluation methods remain executable. The design lesson is to deploy autonomy selectively, rather than delegate every operation to an LLM.

## Quick start

Python 3.12+.

```bash
git clone https://github.com/skrutikov/floor-plan-investigation-agent.git
cd floor-plan-investigation-agent
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. Activate the environment separately in each terminal.

### 1. Compare plans without an API key

```bash
python -m floorplan_agent \
  data/cases/added_partition/preliminary.json \
  data/cases/added_partition/detailed.json \
  --output output/comparison.png \
  --report output/discrepancies.json
```

The example detects a 24 m² room split, a 4 m partition and a 0.8 m door with unchanged total area.

### 2. Run an adaptive investigation

Configure `OPENAI_API_KEY` securely in your shell; do not commit secrets. The default model is `gpt-4.1-mini` (override via `OPENAI_MODEL` or `--model`). Live API calls are billable.

```bash
python -m floorplan_agent.obligations \
  data/cases/added_partition/preliminary.json \
  data/cases/added_partition/detailed.json \
  data/cases/added_partition/evidence_remote_clue.json \
  --strategy obligation_v41 \
  --output output/investigation-v41.json
```

Omit `--strategy` to use the default small-context routing. The JSON report includes findings, evidence IDs, trace, completion state, request counts and token usage.

### 3. Run the event-driven worker

![Event-driven sequence](docs/figures/event-sequence.svg)

In terminal A (with the environment activated and API key set):

```bash
python -m floorplan_agent.events worker
```

In terminal B (activate the same environment):

```bash
python -m floorplan_agent.events publish \
  data/cases/added_partition/preliminary.json \
  data/cases/added_partition/detailed.json \
  data/cases/added_partition/evidence_remote_clue.json

python -m floorplan_agent.events list
python -m floorplan_agent.events show EVENT_ID
```

Replace `EVENT_ID` with the published hash. Republishing identical inputs/configuration is designed to return `"enqueued": false`. Stop the worker with Ctrl+C. A live end-to-end job succeeded on 9 December 2026 in one API request (747 input tokens, 2.82 s). The event producer is simulated by the CLI; there is no file watcher or distributed broker.

## Documentation

| Document | Contents |
| --- | --- |
| [Architecture](docs/architecture.md) | Data model, geometry, retrieval, state, validation and event lifecycle |
| [Evaluation](docs/evaluation.md) | Metrics, historical comparisons, scalability, traces and remaining failure |
| [Figure gallery](docs/figures/README.md) | All recreated diagrams and charts, organized by milestone |
| [Development history](docs/development-history.md) | Archived detailed milestone README and earlier commands |
| [V1](docs/evaluation-v1.md) · [V2](docs/evaluation-v2.md) · [V3](docs/evaluation-v3.md) · [V4](docs/evaluation-v4.md) | Historical experimental reports |

## Scope and next steps

The project uses synthetic text in place of actual inspection images, numerical tolerances for aligned geometry, linear evidence scans, and a local SQLite worker. It is not a production floor-plan verifier. The final stress test revealed a remaining evidence-synthesis error despite full retrieval. Future work: real image inputs with visibility/pose metadata, realistic geometry tolerances, independently labeled cases, finding-level correctness and evidence-grounding metrics, bounded token budgets and version-aware revision processing.

No plan is automatically accepted or modified on the basis of an LLM response.
