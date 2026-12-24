# Intent benchmark (124 commands x 1 runs)

| Mode | Action acc. | Exact match | Macro F1 | Unsafe exec. | Missed cmd | Wrong action | LLM used | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.734 ± 0.000 | 0.726 ± 0.000 | 0.751 | 0.073 | 0.361 | 0.000 | 0.00 | 2.79 | 7.33 |
| hybrid | 0.919 ± 0.000 | 0.911 ± 0.000 | 0.828 | 0.073 | 0.036 | 0.048 | 0.35 | 2.85 | 14438.89 |
| llm_qwen | 0.823 ± 0.000 | 0.806 ± 0.000 | 0.787 | 0.146 | 0.169 | 0.024 | 1.00 | 13965.98 | 14837.02 |
| llm_llama | 0.573 ± 0.000 | 0.556 ± 0.000 | 0.450 | 0.146 | 0.518 | 0.048 | 1.00 | 5627.62 | 6078.8 |

## Exact match by language

| Mode | en | mixed | ru | typo |
|---|---|---|---|---|
| rules | 0.855 | 1.000 | 0.690 | 0.200 |
| hybrid | 0.968 | 1.000 | 0.862 | 0.750 |
| llm_qwen | 0.855 | 0.615 | 0.724 | 0.900 |
| llm_llama | 0.548 | 0.769 | 0.448 | 0.600 |

## Exact match by category

| Mode | ambiguous | fiber_cut | fiber_repair | impairment | provision | provision_typo | query | remove | what_if |
|---|---|---|---|---|---|---|---|---|---|
| rules | 1.000 | 0.667 | 0.600 | 0.800 | 0.724 | 0.000 | 1.000 | 0.643 | 0.857 |
| hybrid | 1.000 | 0.750 | 1.000 | 0.900 | 1.000 | 0.875 | 1.000 | 0.786 | 0.857 |
| llm_qwen | 1.000 | 0.583 | 0.900 | 0.600 | 0.793 | 1.000 | 1.000 | 0.857 | 0.714 |
| llm_llama | 0.833 | 0.833 | 0.600 | 0.300 | 0.310 | 0.375 | 1.000 | 0.214 | 0.762 |

Unsafe exec. = read-only/what-if/ambiguous command parsed as a network change.
Missed cmd = real command parsed as read-only. Wrong action = real command parsed as a different change.
