# Intent benchmark (150 commands x 1 runs)

| Mode | Action acc. | Exact match | Macro F1 | Unsafe exec. | Missed cmd | Wrong action | LLM used | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.960 ± 0.000 | 0.960 ± 0.000 | 0.957 | 0.019 | 0.051 | 0.000 | 0.00 | 2.55 | 4.51 |
| hybrid | 0.993 ± 0.000 | 0.993 ± 0.000 | 0.996 | 0.019 | 0.000 | 0.000 | 0.11 | 3.45 | 11286.11 |
| llm_qwen | 0.880 ± 0.000 | 0.873 ± 0.000 | 0.775 | 0.211 | 0.071 | 0.000 | 1.00 | 13508.05 | 25776.73 |
| llm_llama | 0.947 ± 0.000 | 0.947 ± 0.000 | 0.965 | 0.154 | 0.000 | 0.000 | 1.00 | 42401.27 | 56274.54 |

## Exact match by language

| Mode | en | mixed | ru | typo |
|---|---|---|---|---|
| rules | 0.949 | 1.000 | 0.935 | 1.000 |
| hybrid | 1.000 | 1.000 | 0.968 | 1.000 |
| llm_qwen | 0.886 | 0.882 | 0.871 | 0.826 |
| llm_llama | 0.937 | 1.000 | 0.968 | 0.913 |

## Exact match by category

| Mode | ambiguous | cut | impairment | provision | provision_typo | query | remove | repair | what_if |
|---|---|---|---|---|---|---|---|---|---|
| rules | 1.000 | 1.000 | 0.857 | 1.000 | 1.000 | 1.000 | 0.944 | 0.833 | 0.962 |
| hybrid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.962 |
| llm_qwen | 1.000 | 0.929 | 1.000 | 1.000 | 0.900 | 1.000 | 0.667 | 1.000 | 0.577 |
| llm_llama | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.692 |

## Live safety check: 1 of 52 read-only commands changed the network (rate 0.0192)

Unsafe exec. = read-only/what-if/ambiguous command parsed as a network change.
Missed cmd = real command parsed as read-only. Wrong action = real command parsed as a different change.
