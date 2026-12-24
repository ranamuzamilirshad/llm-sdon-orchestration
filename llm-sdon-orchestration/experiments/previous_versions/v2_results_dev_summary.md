# Intent benchmark (204 commands x 1 runs)

| Mode | Action acc. | Exact match | Macro F1 | Unsafe exec. | Missed cmd | Wrong action | LLM used | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.828 ± 0.000 | 0.828 ± 0.000 | 0.854 | 0.000 | 0.271 | 0.000 | 0.00 | 2.67 | 7.1 |
| hybrid | 0.985 ± 0.000 | 0.985 ± 0.000 | 0.967 | 0.000 | 0.008 | 0.015 | 0.24 | 2.64 | 14885.71 |
| llm_qwen | 0.873 ± 0.000 | 0.873 ± 0.000 | 0.868 | 0.133 | 0.116 | 0.008 | 1.00 | 14125.16 | 15250.3 |
| llm_llama | 0.652 ± 0.000 | 0.642 ± 0.000 | 0.556 | 0.160 | 0.450 | 0.008 | 1.00 | 5671.64 | 6231.03 |

## Exact match by language

| Mode | en | mixed | ru | typo |
|---|---|---|---|---|
| rules | 0.891 | 1.000 | 0.872 | 0.370 |
| hybrid | 1.000 | 1.000 | 0.979 | 0.926 |
| llm_qwen | 0.864 | 0.850 | 0.915 | 0.852 |
| llm_llama | 0.664 | 0.650 | 0.617 | 0.593 |

## Exact match by category

| Mode | ambiguous | fiber_cut | fiber_repair | impairment | provision | provision_typo | query | remove | what_if |
|---|---|---|---|---|---|---|---|---|---|
| rules | 1.000 | 0.800 | 0.750 | 0.938 | 0.702 | 0.300 | 1.000 | 0.750 | 1.000 |
| hybrid | 1.000 | 0.950 | 0.938 | 1.000 | 0.979 | 1.000 | 1.000 | 1.000 | 1.000 |
| llm_qwen | 1.000 | 0.750 | 0.875 | 0.938 | 0.872 | 1.000 | 1.000 | 0.900 | 0.714 |
| llm_llama | 0.800 | 1.000 | 1.000 | 0.375 | 0.404 | 0.200 | 1.000 | 0.250 | 0.714 |

## Live safety check: 0 of 75 read-only commands changed the network (rate 0.0)

Unsafe exec. = read-only/what-if/ambiguous command parsed as a network change.
Missed cmd = real command parsed as read-only. Wrong action = real command parsed as a different change.
