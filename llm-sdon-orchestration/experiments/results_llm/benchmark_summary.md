# Intent benchmark (204 commands x 1 runs)

| Mode | Action acc. | Exact match | Macro F1 | Unsafe exec. | Missed cmd | Wrong action | LLM used | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| llm_qwen | 0.868 ± 0.000 | 0.868 ± 0.000 | 0.864 | 0.133 | 0.124 | 0.008 | 1.00 | 13842.49 | 15196.21 |
| llm_llama | 0.392 ± 0.000 | 0.387 ± 0.000 | 0.144 | 0.027 | 0.915 | 0.031 | 1.00 | 8781.88 | 21887.22 |

## Exact match by language

| Mode | en | mixed | ru | typo |
|---|---|---|---|---|
| llm_qwen | 0.864 | 0.850 | 0.915 | 0.815 |
| llm_llama | 0.455 | 0.300 | 0.362 | 0.222 |

## Exact match by category

| Mode | ambiguous | fiber_cut | fiber_repair | impairment | provision | provision_typo | query | remove | what_if |
|---|---|---|---|---|---|---|---|---|---|
| llm_qwen | 1.000 | 0.750 | 0.812 | 0.938 | 0.872 | 1.000 | 1.000 | 0.900 | 0.714 |
| llm_llama | 0.800 | 0.000 | 0.000 | 0.000 | 0.064 | 0.000 | 1.000 | 0.150 | 1.000 |

Unsafe exec. = read-only/what-if/ambiguous command parsed as a network change.
Missed cmd = real command parsed as read-only. Wrong action = real command parsed as a different change.
