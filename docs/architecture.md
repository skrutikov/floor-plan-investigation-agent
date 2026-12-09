# Architecture and design decisions

[Back to README](../README.md)

![Final architecture](figures/final-architecture.svg)

## Domain and deterministic geometry

The Python package uses Pydantic for validated, immutable models and Shapely for geometric calculations. Coordinates are Cartesian metres, aligned across revisions. Rooms are valid polygons; walls and doors are line segments, with doors linked to host walls. The model rejects invalid polygons, duplicate IDs, zero-length segments and invalid door geometry.

![Example geometry](figures/floor-plan-comparison.svg)

Room correspondence uses connected components of a bipartite graph of positive-area polygon intersections. Equal union footprints without overlapping component rooms allow split/merge classification. Segment changes use line-set differences, independent of endpoint order and exact collinear subdivisions. Numerical tolerances are 1e-6 m and 1e-6 m²; these are not realistic survey tolerances. Room comparisons are pairwise, and evidence search is linear. No registration, snapping or wall-thickness model is implemented.

![Additional geometry cases](figures/validation-geometries.svg)

## Selective evidence investigation

The evidence store indexes synthetic observations by bounding boxes and source type. Geometry and evidence serve different purposes: geometric differences describe the revision; independent observations support or contradict it.

![Remote clue](figures/remote-clue.svg)

The original agent used native Responses API tool calling with a history of calls and results. V2 added explicit budget information, duplicate-call rejection and a reserved submission round.

![V2 budget](figures/execution-budget.svg)

V3 separated application state from audit history and bounded search pages to eight metadata records and inspection batches to four. It also offered a fixed first pass with escalation when inconclusive. The improvement reduced repeated context but did not guarantee investigation completeness.

![Compact state](figures/compact-context.svg)

![Pagination](figures/bounded-retrieval.svg)

![Hybrid routing](figures/hybrid-v3.svg)

## Final obligation-driven protocol

![Obligation loop](figures/obligation-loop.svg)

V4.1 issues deterministic initial queries for every room/segment discrepancy. Room coverage uses the union bounding box of affected polygons; segment coverage uses a 0.5 m margin. Candidate lists are deduplicated and interleaved. Up to eight new observations are exposed per round; previously inspected observations remain available.

The model returns one assessment per change and reviews new observations for relevant references to additional records. A lead contains an exact quote, change ID, bounding box and optional source filter. Python validates the structure and quote, executes read-only retrieval with a 0.5 m margin, and schedules newly discovered records. Duplicate searches are skipped. The model may miss semantic references or extract incorrect coordinates: quotation validation is provenance, not proof.

V4.1 validates findings independently from individual reviews, retains valid reviews and tracks missing ones. Once the entire finite evidence store has been exposed, it uses findings-only output, since further retrieval is impossible. This also applies immediately to the default small-context route (at most eight records and at most 16,000 UTF-8 bytes of serialized evidence).

![Partial validation](figures/partial-validation.svg)

The final report requires valid current findings and no registered pending/unreviewed obligations. A bounded request budget (default eight, configurable 1–20) prevents endless work. Budget exhaustion or execution errors are distinct from a successfully submitted inconclusive assessment.

## Status aggregation

![Deterministic status aggregation](figures/status-aggregation.svg)

Each change has exactly one finding: confirmed, contradicted or unknown. Decisive findings require inspected evidence IDs. Any contradicted finding yields contradicted; all confirmed yields supported; otherwise inconclusive. This does not prevent semantic misclassification. An unchanged comparison requires no model request.

## Events and persistence

![Event sequence](figures/event-sequence.svg)

The publisher accepts immutable validated snapshots and configuration. A SHA-256 hash of canonical serialized input identifies the event, and a SQLite primary key deduplicates publication. The worker polls and claims jobs transactionally, releases the database lock during remote execution and persists the full report.

![Event lifecycle](figures/event-lifecycle.svg)

A successful investigation may conclude inconclusive. Execution failures require explicit retry; interrupted running jobs require manual recovery after confirming the old worker is stopped. Attempt numbers fence stale results. A crash between an API call and persistence may cause repeated billing after retry, so exactly-once API execution is not guaranteed. SQLite is local; no automatic file watcher, broker, distributed worker supervision or revision ordering is implemented.

```bash
python -m floorplan_agent.events worker --once
python -m floorplan_agent.events list
python -m floorplan_agent.events show EVENT_ID
python -m floorplan_agent.events retry EVENT_ID
# Only after verifying the previous worker is stopped:
python -m floorplan_agent.events recover EVENT_ID --worker-stopped
```

All commands default to `output/events.sqlite3`; use `--db PATH` before the subcommand. Protect the database and reports as sensitive data in a real deployment.

## Modules

| Module | Responsibility |
| --- | --- |
| `models.py` | Validated geometry models |
| `detector.py` | Deterministic comparison |
| `visualization.py` | Headless floor-plan rendering |
| `evidence.py` | Spatial metadata and full observation retrieval |
| `agent.py` | V1 and V2 tool-calling agents |
| `hybrid.py` | V3 compact-state and hybrid routing |
| `obligations.py` | V4 and V4.1 review/lead obligations |
| `events.py` | Durable event queue and worker |
| `evaluation.py` | Comparative experiments |
| `scale_cases.py` | Seeded synthetic distractor generation |

The [historical README](development-history.md) preserves additional implementation details and earlier commands.
