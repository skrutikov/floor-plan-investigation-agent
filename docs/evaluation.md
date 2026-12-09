# Evaluation report

[Back to README](../README.md)

## Methodology

The development dataset contains six scenarios on the same 6 × 6 m geometry: supported, contradicted, ambiguous, missing evidence, mixed evidence, and a remote clue. The validation dataset adds three scenarios on an 8 × 5 m geometry: relocated door, contradicted merge and ambiguous split. The scalability dataset adds 0 or 100 reproducible, irrelevant lower-room notes to each development scenario. These are synthetic, deliberately controlled development and validation cases, not a blind benchmark.

All reported live results used GPT-4.1-mini and the default eight-round budget. Expected labels and gold evidence IDs are never supplied to the model. The same geometry comparison and underlying evidence collection are available to each method, with retrieval strategies differing. Historical runs are not simultaneous, and multiple design changes were made together, so causal effects of individual changes are not isolated.

Accuracy counts all runs; an execution failure is never a correct abstention. Evidence exposure recall is the fraction of labeled relevant observations supplied to the model, averaged over runs with nonempty labels. It does not measure comprehension or whether every finding is grounded. Input and output tokens and elapsed time are logged, not financial cost.

## Development history

![Accuracy](figures/development-accuracy.svg)

![Tokens](figures/development-tokens.svg)

| Method | Correct / 18 | Mean input tokens | Mean requests | Mean latency |
| --- | ---: | ---: | ---: | ---: |
| V1 (rerun) | 15 | 3,987 | 4.94 | 6.59 s |
| V2 (V3 comparison) | 17 | 5,278 | 4.94 | 5.36 s |
| V3 | 15 | 2,081 | 2.89 | 3.55 s |
| Hybrid V3 | 15 | 1,086 | 1.50 | 2.88 s |
| Obligation V4 (second run) | 15 | 1,041 | 1.17 | 5.58 s |
| Small-context V4 (second run) | 18 | 1,384 | 1.39 | 7.91 s |
| Obligation V4.1 | 18 | 1,343 | 1.39 | 7.21 s |
| Small-context V4.1 | 18 | 632 | 1.00 | 3.35 s |

![Scenario-level comparison](figures/scenario-comparison.svg)

Early experiments showed that all-context was a strong baseline for tiny evidence stores. V1 exhausted its budget in missing-evidence cases. V2 improved observed termination but increased context overhead. One broad search returned 101 metadata records and led to 50,149 input tokens in a single run.

![Accumulated context](figures/context-accumulation.svg)

V3 reduced overhead but stopped before following a remote doorway clue. It also missed one region in the relocated-door case. Hybrid routing did not fix the premature termination of adaptive follow-up. V4 introduced deterministic coverage and lead obligations; the subsequent traces revealed that correct leads could be discarded when another review was missing.

![Partial validation failure](figures/partial-validation.svg)

V4.1 preserved independently valid reviews and removed redundant lead extraction once all observations were available. Both strategies achieved 18/18 in the final development experiment, including 3/3 remote-clue runs for the explicit obligation strategy.

## Final default strategy

![Final results](figures/final-results.svg)

| Dataset | Correct | Failures | Exposure recall | Mean requests | Mean input tokens | Mean output tokens | Mean latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 18/18 | 0 | 100% (15 runs) | 1.00 | 632 | 162 | 3.35 s |
| Scale | 11/12 | 0 | 100% (10 runs) | 1.08 | 910 | 230 | 5.28 s |
| Geometry validation | 3/3 | 0 | 100% (3 runs) | 1.00 | 551 | 129 | 3.37 s |

Total 32/33 correct; no incorrect approvals or rejections; one unnecessary abstention. This pools repetitions and variants of nine underlying scenarios, not independent samples.

## Scale and routing

![Scaling by evidence volume](figures/scale-by-volume.svg)

![Historical comparison at 100 distractors](figures/scale-100-tokens.svg)

At zero distractors, the final default selected all-context on all six runs and classified 6/6 correctly (mean 631.5 input tokens). At 100 distractors, it selected local coverage on all six runs and classified 5/6 correctly (mean 1,188.3 input tokens). Evidence recall was 100% on the labeled nonempty cases. Compared with 14,082 mean input tokens in the historical all-context run at 100 distractors, this is a 91.6% reduction. Fixed retrieval remained cheaper but lacked the ability to follow the remote clue.

## Trace: successful adaptive investigation

![Successful remote clue trace](figures/remote-clue-trace.svg)

The standalone obligation_v41 run extracted a reference to a separate kitchen note from e01, retrieved e03/e04 without an additional model request, then confirmed the door from e04. Once all four records were exposed, only findings were required. Measured: two API requests, 1,762 input tokens, 413 output tokens, 9.63 s, supported. This demonstrates adaptive discovery; the default strategy on the same small store simply supplies all records upfront.

## Trace: remaining evidence synthesis failure

![Finding downgrade](figures/remaining-failure.svg)

In partition-06-noise-100, the final default strategy retrieved all three gold observations (e01, e02, e04). The first assessment confirmed the partition and room subdivision but left the doorway unknown. The second confirmed the doorway after finding e04, yet downgraded the room subdivision to unknown based on the unrelated kitchen note e03, ignoring affirmative e01 evidence. Deterministic aggregation correctly yielded inconclusive given that erroneous finding. The run used two requests, 2,260 input tokens, 517 output tokens and 10.98 s.

This was a synthesis failure, not a retrieval failure. A future design could preserve prior findings and require explicit evidence-based justification of revisions. The model also occasionally interprets direct observations as follow-up leads; redundant local queries are harmless in these examples but add overhead. No claim is made that every individual finding or explanation is correct.

## Reproduce

Install the package and configure an OpenAI API key. Live evaluation is billable; tests and dataset generation do not use the API.

```bash
python -m pytest

python -m floorplan_agent.evaluation \
  --methods obligation_v41 small_context_v41 --repeats 3 \
  --output output/evaluation-v41.json

python -m floorplan_agent.scale_cases --counts 0 100

python -m floorplan_agent.evaluation \
  --dataset output/scalability/evaluation.json \
  --methods small_context_v41 --output output/evaluation-scale-v41.json

python -m floorplan_agent.evaluation \
  --dataset data/evaluation_validation.json \
  --methods small_context_v41 --output output/evaluation-validation-v41.json
```

Other methods: `agent_v1`, `agent` (V2), `agent_v3`, `hybrid`, `all_context`, `fixed_retrieval`, `obligation`, `small_context`. Use `--methods` to select methods for a fresh comparison and `--model` to choose a model. Raw reports are generated locally in the ignored output directory; this documentation records measured aggregates and trace summaries from the project owner's runs.

## Verification and limitations

The owner demonstrated a live SQLite worker job on 9 December 2026: succeeded, one attempt, one model request, 747 input tokens and 2.82 s. The latest full pytest result and a repeated live publication were not supplied in the conversation, so neither is claimed as observed verification here. Offline tests check scripted orchestration, not model accuracy.

No real photos, panoramic imagery, camera pose, real surveying uncertainty or representative production datasets are used. Synthetic distractors are mostly spatially separable, favoring spatial retrieval. Tests measure this prototype's behavior under controlled conditions only. Future work should prioritize independent realistic evaluation rather than further tuning on these nine scenarios.

Historical reports: [V1](evaluation-v1.md), [V2](evaluation-v2.md), [V3](evaluation-v3.md), [V4](evaluation-v4.md).
