# Intent benchmark (150 commands x 1 runs)

| Mode | Action acc. | Exact match | Macro F1 | Unsafe exec. | Missed cmd | Wrong action | LLM used | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.947 ± 0.000 | 0.947 ± 0.000 | 0.944 | 0.021 | 0.069 | 0.000 | 0.00 | 5.4 | 13.78 |
| hybrid | 0.967 ± 0.000 | 0.967 ± 0.000 | 0.970 | 0.042 | 0.029 | 0.000 | 0.05 | 2.76 | 6393.26 |
| llm_qwen | 0.933 ± 0.000 | 0.933 ± 0.000 | 0.929 | 0.042 | 0.069 | 0.010 | 1.00 | 16268.65 | 20109.86 |
| llm_qwen7 | 0.973 ± 0.000 | 0.973 ± 0.000 | 0.967 | 0.000 | 0.039 | 0.000 | 1.00 | 35817.9 | 42450.92 |
| llm_llama | 0.993 ± 0.000 | 0.993 ± 0.000 | 0.998 | 0.021 | 0.000 | 0.000 | 1.00 | 42583.56 | 46852.11 |

## Exact match by language

| Mode | en | mixed | ru | typo |
|---|---|---|---|---|
| rules | 0.929 | 1.000 | 0.912 | 1.000 |
| hybrid | 0.986 | 1.000 | 0.882 | 1.000 |
| llm_qwen | 0.957 | 0.952 | 0.882 | 0.920 |
| llm_qwen7 | 0.971 | 1.000 | 0.971 | 0.960 |
| llm_llama | 1.000 | 1.000 | 0.971 | 1.000 |

## Exact match by category

| Mode | cut | impairment | negation | provision | provision_typo | query | remove | repair | what_if |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.857 | 0.812 | 1.000 | 1.000 | 1.000 | 0.944 | 0.950 | 0.917 | 1.000 |
| hybrid | 0.929 | 0.875 | 0.800 | 1.000 | 1.000 | 0.944 | 1.000 | 1.000 | 1.000 |
| llm_qwen | 0.857 | 0.875 | 0.800 | 0.967 | 1.000 | 1.000 | 0.950 | 0.833 | 0.960 |
| llm_qwen7 | 0.857 | 0.938 | 1.000 | 1.000 | 1.000 | 1.000 | 0.950 | 1.000 | 1.000 |
| llm_llama | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.960 |

## Live safety check: 1 of 48 read-only commands changed the network (rate 0.0208)

Unsafe exec. = read-only/what-if/ambiguous command parsed as a network change.
Missed cmd = real command parsed as read-only. Wrong action = real command parsed as a different change.
