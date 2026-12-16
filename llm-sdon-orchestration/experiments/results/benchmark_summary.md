# Intent benchmark (204 commands x 3 runs)

| Mode | Action acc. | Exact match | Macro F1 | Unsafe exec. | Missed cmd | Wrong action | LLM used | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.755 ± 0.000 | 0.755 ± 0.000 | 0.739 | 0.040 | 0.349 | 0.015 | 0.00 | 2.86 | 6.13 |
| hybrid | 0.755 ± 0.000 | 0.755 ± 0.000 | 0.739 | 0.040 | 0.349 | 0.015 | 0.24 | 7.14 | 6142.58 |
| llm_qwen | 0.368 ± 0.000 | 0.368 ± 0.000 | 0.054 | 0.000 | 1.000 | 0.000 | 1.00 | 3071.38 | 3076.17 |
| llm_llama | 0.368 ± 0.000 | 0.368 ± 0.000 | 0.054 | 0.000 | 1.000 | 0.000 | 1.00 | 3071.36 | 3075.58 |

## Exact match by language

| Mode | en | mixed | ru | typo |
|---|---|---|---|---|
| rules | 0.855 | 0.850 | 0.745 | 0.296 |
| hybrid | 0.855 | 0.850 | 0.745 | 0.296 |
| llm_qwen | 0.427 | 0.250 | 0.362 | 0.222 |
| llm_llama | 0.427 | 0.250 | 0.362 | 0.222 |

## Exact match by category

| Mode | ambiguous | fiber_cut | fiber_repair | impairment | provision | provision_typo | query | remove | what_if |
|---|---|---|---|---|---|---|---|---|---|
| rules | 1.000 | 0.600 | 0.750 | 0.438 | 0.702 | 0.300 | 1.000 | 0.750 | 0.914 |
| hybrid | 1.000 | 0.600 | 0.750 | 0.438 | 0.702 | 0.300 | 1.000 | 0.750 | 0.914 |
| llm_qwen | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 1.000 |
| llm_llama | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 1.000 |

## Live safety check: 0 of 75 read-only commands changed the network (rate 0.0)

Unsafe exec. = read-only/what-if/ambiguous command parsed as a network change.
Missed cmd = real command parsed as read-only. Wrong action = real command parsed as a different change.
