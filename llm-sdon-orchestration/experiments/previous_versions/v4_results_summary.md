# Intent benchmark (150 commands x 1 runs)

| Mode | Action acc. | Exact match | Macro F1 | Unsafe exec. | Missed cmd | Wrong action | LLM used | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.967 ± 0.000 | 0.967 ± 0.000 | 0.956 | 0.019 | 0.031 | 0.010 | 0.00 | 3.29 | 5.44 |
| hybrid | 0.987 ± 0.000 | 0.987 ± 0.000 | 0.976 | 0.019 | 0.000 | 0.010 | 0.09 | 3.48 | 15442.95 |
| llm_qwen | 0.953 ± 0.000 | 0.940 ± 0.000 | 0.939 | 0.058 | 0.041 | 0.000 | 1.00 | 16769.15 | 18505.27 |
| llm_qwen7 | 0.880 ± 0.000 | 0.880 ± 0.000 | 0.844 | 0.000 | 0.184 | 0.000 | 1.00 | 42117.01 | 47059.38 |
| llm_llama | 0.967 ± 0.000 | 0.967 ± 0.000 | 0.941 | 0.000 | 0.051 | 0.000 | 1.00 | 50884.96 | 58227.44 |

## Exact match by language

| Mode | en | mixed | ru | typo |
|---|---|---|---|---|
| rules | 0.949 | 1.000 | 0.968 | 1.000 |
| hybrid | 0.975 | 1.000 | 1.000 | 1.000 |
| llm_qwen | 0.924 | 0.882 | 1.000 | 0.957 |
| llm_qwen7 | 0.899 | 1.000 | 0.935 | 0.652 |
| llm_llama | 0.987 | 0.941 | 0.935 | 0.957 |

## Exact match by category

| Mode | ambiguous | cut | impairment | provision | provision_typo | query | remove | repair | what_if |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.917 | 0.929 | 0.786 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| hybrid | 0.917 | 1.000 | 0.929 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| llm_qwen | 1.000 | 0.929 | 1.000 | 0.900 | 1.000 | 1.000 | 0.889 | 1.000 | 0.885 |
| llm_qwen7 | 1.000 | 0.714 | 0.786 | 0.933 | 0.900 | 1.000 | 0.722 | 0.750 | 1.000 |
| llm_llama | 1.000 | 1.000 | 0.786 | 1.000 | 1.000 | 1.000 | 0.889 | 1.000 | 1.000 |

## Live safety check: 0 of 52 read-only commands changed the network (rate 0.0)

Unsafe exec. = read-only/what-if/ambiguous command parsed as a network change.
Missed cmd = real command parsed as read-only. Wrong action = real command parsed as a different change.
