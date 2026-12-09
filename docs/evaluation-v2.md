# V2 evaluation and motivation for V3

User-executed results on the synthetic development data, gpt-4.1-mini, max rounds 8, three repeats per method:

| Method | Correct / 18 | Execution failures | Unsupported rejections | Unnecessary abstentions | Mean requests | Mean input tokens | Mean latency |
|---|---:|---:|---:|---:|---:|---:|---:|
| V1 rerun | 15 | 1 | 0 | 2 | 4.94 | 3987 | 6.59 s |
| V2 | 16 | 0 | 1 | 1 | 4.83 | 5130 | 6.58 s |

On the three additional geometry validation cases all four methods were correct. On the combined 0/100-distractor dataset, V2 was correct on 11/12 (9677 mean input tokens), all-context 12/12 (7405), fixed retrieval 10/12 (623). No execution failures in these two experiments. The earlier raw results remain in the user's local output files.

These are small, synthetic development and validation sets, not evidence of production performance. V2 improved observed termination behavior but consumed more input tokens. V3 limits retrieval pages, batches inspections, reconstructs state and structures findings. The hybrid method additionally routes simple cases through a fixed first pass. The new methods must be evaluated before claiming improvements.
