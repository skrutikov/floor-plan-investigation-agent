# V3 and hybrid evaluation (before obligation-driven redesign)

Measured by the project owner using gpt-4.1-mini and eight-round budget.

| Dataset | Method | Correct | Mean input tokens | Mean requests | Mean latency |
|---|---|---:|---:|---:|---:|
| Development (3 repeats) | V2 | 17/18 | 5278 | 4.94 | 5.36 s |
| Development | V3 | 15/18 | 2081 | 2.89 | 3.55 s |
| Development | Hybrid | 15/18 | 1086 | 1.50 | 2.88 s |
| Scale (0 and 100 distractors) | V2 | 12/12 | 5879 | 4.92 | 6.23 s |
| Scale | V3 | 10/12 | 2113 | 2.92 | 4.45 s |
| Scale | Hybrid | 10/12 | 1080 | 1.50 | 3.06 s |
| Scale | Fixed retrieval | 10/12 | 623 | 1 | 1.99 s |
| Scale | All context | 11/12 | 7405 | 1 | 3.18 s |
| Geometry validation | V3 | 2/3 | 2092 | 3 | 5.42 s |
| Geometry validation | Hybrid | 3/3 | 957 | 1.33 | 4.03 s |
| Geometry validation | Fixed retrieval | 3/3 | 630 | 1 | 2.72 s |
| Geometry validation | All context | 3/3 | 630 | 1 | 2.12 s |

All runs submitted a conclusion; no execution failures. The development accuracy regression was entirely in the remote-clue scenario. In the individual hybrid trace, the first assessment was inconclusive and the second simply repeated it without retrieving additional evidence. The relocated-door V3 trace searched only the former doorway and missed evidence at the new location. These failures motivate explicit coverage and lead obligations. Token savings reflect both shorter context and fewer investigative actions; the causal contribution of each change is not isolated.

Raw reports remain in the project owner's local output directory. These are synthetic development/validation scenarios, not a blind benchmark. No live V4 result is claimed here.
