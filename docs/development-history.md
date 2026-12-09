# Original milestone documentation

Archived from the pre-documentation README at commit [`6e5ce27`](https://github.com/skrutikov/floor-plan-investigation-agent/commit/6e5ce2768eaaebc360b7be420c87a2f08074b412). This is historical documentation; use the current README for final results and quick-start commands.

# Floor Plan Investigation Agent

A research prototype exploring whether an AI agent can investigate discrepancies between preliminary and detailed floor plans more effectively than a fixed workflow. Geometry calculations remain deterministic; the agent decides which evidence to investigate and when to escalate to a human reviewer.

## Milestone 5.3 — obligation-driven investigation

This version loads and validates synthetic floor plans, renders two revisions side by side and detects room and segment changes. It also provides read-only spatial retrieval of synthetic evidence. A read-only LLM agent now investigates the detected changes using evidence tools and submits a recommendation for human review.

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell alternative: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest
python -m floorplan_agent data/cases/added_partition/preliminary.json data/cases/added_partition/detailed.json --output output/comparison.png --report output/discrepancies.json
```

Python 3.12+ is required. The CLI writes a PNG without requiring a display or an API key.

## Data convention

Coordinates are planar Cartesian coordinates in metres, with a shared origin and orientation across revisions. Rooms are polygons; walls are line segments; doors are openings defined by two endpoints and a host wall ID. Walls represent centre lines, not thickness. IDs are local to each plan revision. Rooms may touch or overlap (overlap is a future investigation finding). Input validation rejects invalid polygons, zero-length segments, duplicate IDs and invalid door references or positions. Door endpoints must be within 1 micrometre of the host segment.

The example represents a 6 × 6 m property. The preliminary plan has three rooms; the detailed plan has four, with the original 24 m² living room divided into a 16 m² living room and an 8 m² office. Total area stays at 36 m². These synthetic plans are not evidence of which revision is correct.

## Discrepancy detection

Rooms are connected in a bipartite graph when their polygons intersect with positive area above 1e-6 m². Connected components classify additions, removals, renames, reshapes, splits, merges and more complex reconfigurations. A split or merge requires equal union footprints within the area tolerance and no overlapping component rooms above that tolerance. Total covered area is measured by polygon union, not the sum of room areas.

Wall and door changes use geometric line-set differences, independent of IDs, endpoint order and exact collinear segment subdivisions. Only line fragments longer than 1e-6 m are reported. This does not yet snap nearly coincident walls, align plans, assess duplicate overlapping segments, or classify geometric defects independently of revision differences. Slight offsets may produce complex room reconfigurations or removed/added walls. The thresholds are numerical tolerances for synthetic data, not realistic surveying tolerances. Room correspondence currently compares all pairs.

The example report identifies a split of the living room into living room and office, a 4 m added partition and a 0.8 m added door, with no change in covered floor area. These are geometric observations, not proof that the detailed revision is correct.

## Evidence retrieval

Three independent alternative scenarios share the same two floor-plan revisions: supported, contradicted and ambiguous. Each contains synthetic text observations in place of actual photographs, plus an unrelated kitchen note. They are alternatives, not observations to combine. No real images or computer vision are used.

Search the area of the added partition (x=4, y=2..6):

```bash
python -m floorplan_agent.evidence data/cases/added_partition/evidence_supported.json --property-id synthetic-001 --bounds 4 2 4 6
python -m floorplan_agent.evidence data/cases/added_partition/evidence_supported.json --inspect e01
```

Search returns metadata only; inspection returns the full observation. Bounds may be points, horizontal/vertical lines or rectangles. An optional nonnegative margin is measured in metres; results are sorted by geometric distance then ID. An optional source filter selects photo observations or site notes. Coverage is a synthetic spatial index, not a model of camera visibility or reliability. Retrieval currently scans all records.

The agent receives records rather than scenario filenames or expected labels. The files are deliberately named for human readability; evaluation must not leak these names into model context. No conclusions are stored in the metadata. These three simple scenarios are a starting point, not a representative benchmark.

## Run the agent

Install the updated package, then configure an OpenAI API key in the shell (never commit it). The default model is gpt-4.1-mini; override with OPENAI_MODEL or --model. API access and model availability depend on your account. Requests may incur charges.

```bash
python -m pip install -e ".[dev]"
read -rsp "OpenAI API key: " OPENAI_API_KEY; echo
export OPENAI_API_KEY
python -m floorplan_agent.agent data/cases/added_partition/preliminary.json data/cases/added_partition/detailed.json data/cases/added_partition/evidence_supported.json --output output/investigation.json
```

The OpenAI Responses API receives only the comparison initially, then tool outputs. The model chooses one of three tools per round: search_evidence (metadata only), inspect_evidence (observations of discovered IDs), submit_conclusion (structured assessment). Python owns all geometry, input validation, evidence access, execution, and termination. Invalid calls return errors for the model to recover from. Decisive assessments require inspected evidence references; this validates provenance, not factual correctness. No files are modified by the tools. The report records tool calls and outputs, status, termination reason, token usage, request count and elapsed time. All submitted recommendations remain subject to human review. The default eight rounds include the final submission; the configurable range is 1–20. Each request is limited to 1500 output tokens, with a 30-second SDK timeout and no automatic retries. API errors and exhausted budgets yield an inconclusive report and nonzero CLI exit. An unchanged comparison skips the API.

Repeat with evidence_contradicted.json or evidence_ambiguous.json; expected statuses are contradicted and inconclusive respectively. These expectations are not supplied to the model. Offline tests exercise orchestration using scripted tool calls; they do not establish actual LLM accuracy. The supported scenario has also been executed successfully with gpt-4.1-mini (one live run). The comparative evaluation below is the next experiment. The three synthetic cases are intentionally simple and do not yet establish a benefit over fixed workflows.

## Comparative evaluation

Run the six synthetic development cases with three architectures using the same model:

```bash
python -m floorplan_agent.evaluation --limit 1
python -m floorplan_agent.evaluation --output output/evaluation.json
```

The first command is a paid smoke test (one case, three methods); the second runs all six cases (18 investigations, at most 60 API requests with the default eight-round agent limit). Use --methods agent all_context fixed_retrieval to select methods, --repeats 3 for repeated trials, and --model to select a model. Each run records the complete report. No API calls are made by unit tests.

- agent: adaptive search and inspection, bounded by the existing round limit.
- all_context: all evidence in a single request; no retrieval decisions.
- fixed_retrieval: predetermined spatial search around changed segments with a 0.5 m margin, followed by one request. Room-only changes fall back to all records. This is a fixed LLM workflow, not a pure rule-based semantic classifier.

All approaches receive the same deterministic comparison and have access to the same underlying evidence collection, but their retrieval strategies deliberately differ. The one-shot methods can only cite provided IDs. Expected labels, case descriptions and filenames stay outside model context. The new cases include missing evidence, a contradicted doorway despite a confirmed partition, and a note recorded outside the initial region that is discoverable via a clue in a local observation. The latter uses intentionally imperfect spatial metadata to test adaptive retrieval.

Accuracy uses all runs as denominator; execution failures never count as a correct inconclusive response. The report separates submitted accuracy, execution failures, unsupported approvals/rejections, unnecessary abstentions, confusion counts, requests, token usage and latency. It does not measure factual accuracy of explanations or actual financial cost. Citation validation establishes provenance only. All recommendations still require human review.

These six cases share one geometry and are hand-authored development cases, not a held-out benchmark. The remote-clue case favors adaptive retrieval over a local-only fixed strategy by design; all-context is a strong control at this small scale. Do not claim general superiority from this dataset. Add varied floor plans, larger evidence sets and held-out labels before drawing broader conclusions.

## Agent optimization (v2)

The [original evaluation](evaluation-v1.md) found two round-limit failures and two unnecessary abstentions in 18 agent runs. The all-context baseline achieved 18/18 on the small development dataset.

V2 (the default agent) gives the model the remaining budget and discovered/unread IDs, restricts the last round to conclusion submission, rejects exact duplicate searches and repeated inspections, and instructs the model to follow relevant evidence references outside the original discrepancy region. Search results expose new and unread IDs. These controls do not guarantee a correct or valid final submission. Different but overlapping queries are still allowed; the model must judge their usefulness. The original v1 policy remains selectable and retains its prompt, tool availability and result format.

Preserve the previous raw results locally before running more experiments:

```bash
cp -n output/evaluation.json output/evaluation-v1.json
python -m pytest
python -m floorplan_agent.evaluation --methods agent_v1 agent --repeats 3 --output output/evaluation-v1-v2.json
```

The last command performs 36 paid investigations (up to 288 API requests at eight rounds each). For a cheaper first pass use --repeats 1. The method named agent is v2; agent_v1 is the original. The individual agent CLI also accepts --policy v1 or --policy v2. The original six cases are regression/development cases, not held-out evidence. Two additional experiments are now available:

### Geometry validation

```bash
python -m floorplan_agent.evaluation --dataset data/evaluation_validation.json --methods agent_v1 agent all_context fixed_retrieval --output output/evaluation-validation.json
```

Three new cases on an 8 × 5 m layout cover relocated doors, room merges and ambiguous splits. They were authored after the v2 strategy was specified and are separate from the six development cases, but are still hand-authored synthetic validation cases, not an independent blinded benchmark.

### Evidence-volume stress test

```bash
python -m floorplan_agent.scale_cases --counts 0 100
python -m floorplan_agent.evaluation --dataset output/scalability/evaluation.json --output output/evaluation-scale.json
```

The generator makes no API requests. It adds seeded, reproducible irrelevant lower-room notes, preserving original evidence and expected labels. The evaluation makes paid requests (36 investigations with the defaults above); use --limit 2 for a small smoke test or --counts 0 100 500 for more volumes. The generated cases are interleaved by source case and volume; case IDs include the number of distractors. Compare individual runs at equal volumes, rather than only the combined summary. The synthetic distractors are easy to identify and mostly spatially separable; this is a stress test of evidence volume, not proof of realistic visual or retrieval performance. It intentionally retains the original geometry and does not model image tokens.

## Hybrid investigation (milestone 5.2)

V1 and V2 remain unchanged. The new methods are opt-in: **agent_v3** uses compact state and per-change findings from the beginning; **hybrid** first retrieves local evidence deterministically and asks for a one-shot structured assessment. A decisive first pass ends the investigation. An inconclusive first pass escalates and reuses inspected evidence and preliminary findings. No local evidence or more than eight local matches routes directly to adaptive investigation. Errors are reported, not silently counted as valid abstentions.

V3 searches return at most eight metadata records per page, with a total and next offset. The model can inspect up to four discovered unread records per call. Repeated pages and inspections are rejected. Each request is a fresh state snapshot with inspected observations, unread metadata, compact query progress and the previous error; raw historic tool results are retained in the audit trace but not replayed. Full inspected text remains available once per request. This bounds result counts, not arbitrary text length or exact token consumption. The shared max-rounds budget includes the fixed assessment, if used, and reserves the final adaptive round for submission.

Each room or segment change gets a unique report-local ID and must receive exactly one confirmed, contradicted or unknown finding with an explanation. Decisive findings require inspected evidence citations. Python aggregates: any contradicted -> contradicted; all confirmed -> supported; otherwise inconclusive. This prevents inconsistent aggregate labels, not semantic mistakes in individual assessments. Human review remains mandatory.

```bash
python -m pytest
python -m floorplan_agent.hybrid data/cases/added_partition/preliminary.json data/cases/added_partition/detailed.json data/cases/added_partition/evidence_remote_clue.json
python -m floorplan_agent.evaluation --methods agent agent_v3 hybrid --repeats 3 --output output/evaluation-v3-hybrid.json
```

The evaluation preserves structured findings and route counts. The default methods remain unchanged for reproducibility. Compare agent (V2), agent_v3 and hybrid to distinguish the combined structured/compact redesign from routing. The comparison is not an isolated ablation of every optimization. Use the same model, dataset and budget. All live evaluations are billable; offline tests are not.

```bash
python -m floorplan_agent.evaluation --dataset data/evaluation_validation.json --methods agent_v3 hybrid fixed_retrieval all_context --output output/evaluation-validation-v3.json
python -m floorplan_agent.scale_cases --counts 0 100
python -m floorplan_agent.evaluation --dataset output/scalability/evaluation.json --methods agent agent_v3 hybrid fixed_retrieval all_context --output output/evaluation-scale-v3.json
```

Do not infer correctness of individual findings from a correct aggregate label. A decisive first pass can miss remote contradictory evidence; the routing is an experimental trade-off rather than a guarantee of completeness. All cases still use synthetic textual evidence. See [V2 evaluation](evaluation-v2.md) for the motivation.

## Obligation-driven investigation (milestone 5.3)

The prior experiments found that V3 and Hybrid saved tokens but repeatedly stopped without following a remote doorway clue. V3 also omitted a search around a relocated door. See [V3 results](evaluation-v3.md).

Two new opt-in evaluation methods preserve all earlier baselines:
- `obligation`: deterministic initial queries per room and segment change, bounded batches of full observations, and model-generated findings plus an explicit review of each newly exposed observation for actionable spatial references.
- `small_context`: the same assessment protocol with all observations supplied upfront when the collection has at most eight records and the serialized store is at most 16,000 UTF-8 bytes; otherwise it uses the obligation strategy. The byte limit is a heuristic, not a token budget.

Room queries use the bounding box of affected old/new polygons; segment queries use a 0.5 m margin. Python interleaves initial candidate lists, deduplicates IDs, and supplies at most eight new observations per API round. Previously exposed observations remain available in compact state. Each model assessment must cover every change and review every new record exactly once. A spatial lead cites an inspected source using an exact quotation, a change ID, a bounding box and optional source filter. Python executes the read-only query with a 0.5 m margin, prioritizes newly discovered candidates, and defers final submission until the registered backlog is empty. Duplicate queries are skipped. Unresolved backlog at the API limit is an explicit round-limit failure, not a successful abstention. There is no separate API call merely to execute a lead.

This enforces execution of **declared** leads, not discovery of every possible semantic reference. A quote verifies provenance, not that the extracted coordinates are correct. Nonspatial references and unmentioned remote evidence may still be missed. Full-context size grows with inspected records, and local bounding boxes may include irrelevant records. These are bounded synthetic experiments, not production coverage guarantees.

The dataset now includes hand-labeled relevant observation IDs for all nine scenarios. The evaluation reports mean evidence exposure recall and the fraction of labeled nonempty runs with full exposure; this measures availability of full observations, not proof that the model read or correctly interpreted them. Empty/missing labels are excluded. Gold IDs never enter model context; generated noise cases inherit the same labels.

```bash
python -m pytest
python -m floorplan_agent.obligations data/cases/added_partition/preliminary.json data/cases/added_partition/detailed.json data/cases/added_partition/evidence_remote_clue.json
python -m floorplan_agent.evaluation --methods obligation small_context --repeats 3 --output output/evaluation-obligations.json
python -m floorplan_agent.evaluation --dataset data/evaluation_validation.json --methods obligation small_context --output output/evaluation-validation-obligations.json
python -m floorplan_agent.scale_cases --counts 0 100
python -m floorplan_agent.evaluation --dataset output/scalability/evaluation.json --methods obligation small_context --output output/evaluation-scale-obligations.json
```

All live commands make paid API requests. Add earlier methods to --methods for a fresh controlled comparison; saved earlier runs are a historical baseline, not a paired live rerun. Unit tests use scripted responses and do not establish model accuracy.

## V4.1: partial response acceptance

The original V4 methods remain unchanged. The new `obligation_v41` and
`small_context_v41` methods independently validate findings and individual
reviews. Valid new reviews survive omitted or invalid sibling reviews and
invalid findings. Missing reviews remain obligations; already accepted reviews
are ignored. New and reviewed observations are separated in the model context.
A final assessment requires valid findings for the current context and no
remaining obligations. When every observation in the finite store is already
available, the model submits findings alone; lead discovery cannot retrieve
anything new. The individual obligations CLI defaults to small_context_v41.

```bash
python -m pytest
python -m floorplan_agent.evaluation --methods obligation_v41 small_context_v41 --repeats 3 --output output/evaluation-v41.json
```

This is a narrow correction motivated by the [V4 results](evaluation-v4.md),
not a measured improvement yet. Lead extraction remains semantic and imperfect.

## Event-driven execution (milestone 6)

The local event publisher accepts a `floor_plan_updated` event containing
validated snapshots of both plan revisions and evidence, plus model, strategy
and round budget. A SHA-256 hash of canonical serialized inputs is the event
ID. Republishing identical inputs/configuration does not enqueue another job,
even after completion. Changes in evidence or configuration create a new event.
The publisher is an explicit integration boundary: an external drafting
application can call it when a revision is saved. It does not monitor file
changes by itself.

The standard-library SQLite queue stores inputs, status and the complete
investigation report. A foreground worker polls for new jobs, atomically claims
one, calls V4.1 (small-context routing by default), and persists the result.
A successful inconclusive assessment is a completed job, not an execution
failure. Failed or interrupted jobs are not automatically retried, to avoid
unintentionally repeating billed API calls. The worker does not modify plans.

Terminal A (start the worker after configuring OPENAI_API_KEY):

```bash
python -m floorplan_agent.events worker
```

Terminal B (publish an update):

```bash
python -m floorplan_agent.events publish data/cases/added_partition/preliminary.json data/cases/added_partition/detailed.json data/cases/added_partition/evidence_remote_clue.json
python -m floorplan_agent.events list
```

Copy the event ID from the publisher or list:

```bash
python -m floorplan_agent.events show EVENT_ID
```

Publish the same command again: `enqueued: false`; no duplicate job or API
request should result. Stop the worker with Ctrl+C. For batch/manual testing,
`python -m floorplan_agent.events worker --once` handles at most one queued job.
All commands use `output/events.sqlite3` unless `--db PATH` precedes the
subcommand. Publishing, listing and tests do not make API requests.

For failed jobs, inspect the report first, then explicitly retry with
`python -m floorplan_agent.events retry EVENT_ID`. If a worker crashed while a
job was running, verify the previous worker has stopped before issuing
`python -m floorplan_agent.events recover EVENT_ID --worker-stopped` followed by
retry. The attempt counter prevents an obsolete worker from overwriting a
newer attempt's result. It cannot guarantee exactly-once remote API execution
across a crash between the API request and database commit. No automatic
retries, broker, distributed worker supervision, revision ordering or file
watcher are implemented. The SQLite database includes evidence and reports;
keep it local and protect it as sensitive data in a real deployment.

## Roadmap

1. Domain models and visualization (complete).
2. Deterministic discrepancy detection and unit tests (complete).
3. Evidence store with synthetic observations (complete); actual imagery is future work.
4. Bounded LLM tool-calling loop with traceable conclusions and human escalation (complete).
5. Evaluation against fixed workflows and direct LLM reasoning using labeled cases (baseline measured).
   - 5.1 Budget-aware agent optimization (comparative runs measured).
   - 5.2 Hybrid architecture and compact context (comparative runs measured).
   - 5.3 Obligation-driven investigation (comparative runs measured; V4.1 correction implemented).
6. Event-driven investigation of updated floor plans (implemented; verification pending).
7. Portfolio documentation and final evaluation.

Synthetic cases provide controlled ground truth for future experiments, not evidence of performance on real restoration projects.
