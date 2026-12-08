# Floor Plan Investigation Agent

A research prototype exploring whether an AI agent can investigate discrepancies between preliminary and detailed floor plans more effectively than a fixed workflow. Geometry calculations remain deterministic; a future agent will decide which evidence to investigate and when to escalate to a human reviewer.

## Milestone 3 — independent evidence retrieval

This version loads and validates synthetic floor plans, renders two revisions side by side and detects room and segment changes. It also provides read-only spatial retrieval of synthetic evidence. It does not yet use an LLM or establish which revision is correct.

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

The future agent will receive records rather than scenario filenames or expected labels. The files are deliberately named for human readability; evaluation must not leak these names into model context. No conclusions are stored in the metadata. These three simple scenarios are a starting point, not a representative benchmark.

## Roadmap

1. Domain models and visualization (complete).
2. Deterministic discrepancy detection and unit tests (complete).
3. Evidence store with synthetic observations (this milestone); actual imagery is future work.
4. Bounded LLM tool-calling loop with traceable conclusions and human escalation.
5. Evaluation against fixed workflows and direct LLM reasoning using labeled cases.
6. Event-driven investigation of updated floor plans.

Synthetic cases provide controlled ground truth for future experiments, not evidence of performance on real restoration projects.
