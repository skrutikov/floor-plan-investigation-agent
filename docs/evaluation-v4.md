# V4 evaluation and V4.1 motivation

Measured with gpt-4.1-mini and eight-round budget. Development: six synthetic
cases repeated three times. Scale: six cases with 0 and 100 distractors.

| Dataset | Method | Correct | Mean input tokens | Mean latency | Evidence exposure recall |
|---|---|---:|---:|---:|---:|
| Development, first run | obligation | 16/18 | 1130 | 5.92 s | not retained |
| Development, first run | small_context | 18/18 | 1483 | 8.80 s | not retained |
| Development, second run | obligation | 15/18 | 1041 | 5.58 s | 93.3% |
| Development, second run | small_context | 18/18 | 1384 | 7.91 s | 100% |
| Scale | obligation | 11/12 | 1078 | 6.05 s | 96.7% |
| Scale | small_context | 11/12 | 1178 | 7.34 s | 96.7% |
| Geometry validation | obligation | 3/3 | 889 | 5.43 s | 100% |
| Geometry validation | small_context | 3/3 | 889 | 6.45 s | 100% |

No execution failures. The individual remote-clue investigation succeeded in
four requests, with two rejected assessments after retrieving the correct note.
In two failed development repetitions a correct lead was lost when an empty
review was omitted. The third failed remote-clue run also lacked the decisive
observation. V4.1 preserves valid reviews independently, keeps missing reviews
pending, and skips lead extraction once all records are exposed. These are
historical synthetic development results; the revised policy needs verification.
