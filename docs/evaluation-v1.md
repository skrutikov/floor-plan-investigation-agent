# Baseline evaluation: original agent (v1)

Source: user-executed CLI logs, 8 December 2026. Code revision [43ec748](https://github.com/skrutikov/floor-plan-investigation-agent/commit/43ec748e01edcdb21196f97fa5397206d3ec9fc7). Model: gpt-4.1-mini; max rounds: 8. Six synthetic cases sharing one geometry, three repeats per method. These are development results, not a held-out benchmark. Full traces are retained in the user's local evaluation JSON; this document preserves the aggregate results, not the raw JSON.

| Method | Correct / 18 | Execution failures | Unnecessary abstentions | Mean requests | Mean input tokens | Mean output tokens | Mean latency (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Agent v1 | 14 | 2 | 2 | 5.11 | 4193.39 | 262.44 | 6.72 |
| All context | 18 | 0 | 0 | 1 | 728.50 | 168.06 | 2.69 |
| Fixed retrieval | 15 | 0 | 3 | 1 | 623.17 | 140.28 | 2.41 |

No unsupported approvals or rejections were recorded by the classification metric. This does not imply factual correctness of every explanation.

- Missing evidence: two v1 runs exhausted eight rounds without submitting.
- Remote clue: v1 followed the reference successfully in one of three repetitions; fixed retrieval missed the external record in all three.
- Some explanations overstated what an unrelated kitchen note established.

The all-context baseline is strongest on these small evidence collections. V2 changes the prompt and loop together: explicit remaining budget, reserved submission round, relevant-reference strategy, and duplicate-call rejection. Compare v1 and v2 on identical cases, model and limits; any improvement cannot be attributed to a single change without ablation. A final submission attempt can still fail. A correct inconclusive classification is not proof of exhaustive retrieval.

