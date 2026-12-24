# Intent benchmark (150 commands x 1 runs)

| Mode | Action acc. | Exact match | Macro F1 | Unsafe exec. | Missed cmd | Wrong action | LLM used | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.927 ± 0.000 | 0.927 ± 0.000 | 0.889 | 0.000 | 0.088 | 0.020 | 0.00 | 2.96 | 5.71 |
| hybrid | 0.960 ± 0.000 | 0.960 ± 0.000 | 0.946 | 0.000 | 0.039 | 0.020 | 0.06 | 2.84 | 8343.45 |
| llm_qwen | 0.853 ± 0.000 | 0.853 ± 0.000 | 0.833 | 0.021 | 0.167 | 0.039 | 1.00 | 11389.77 | 14049.42 |
| llm_qwen7 | 0.947 ± 0.000 | 0.940 ± 0.000 | 0.944 | 0.042 | 0.039 | 0.020 | 1.00 | 30231.24 | 35201.39 |
| llm_llama | 0.947 ± 0.000 | 0.947 ± 0.000 | 0.953 | 0.125 | 0.020 | 0.000 | 1.00 | 35052.54 | 41163.78 |

## Exact match by language

| Mode | en | mixed | ru | typo |
|---|---|---|---|---|
| rules | 0.917 | 1.000 | 0.879 | 0.957 |
| hybrid | 0.958 | 1.000 | 0.909 | 1.000 |
| llm_qwen | 0.903 | 0.864 | 0.758 | 0.826 |
| llm_qwen7 | 0.931 | 0.955 | 0.909 | 1.000 |
| llm_llama | 0.931 | 1.000 | 0.909 | 1.000 |

## Exact match by category

| Mode | cut | impairment | negation | provision | provision_typo | query | remove | repair | what_if |
|---|---|---|---|---|---|---|---|---|---|
| rules | 0.929 | 0.625 | 1.000 | 1.000 | 1.000 | 1.000 | 0.850 | 0.917 | 1.000 |
| hybrid | 0.929 | 0.750 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.917 | 1.000 |
| llm_qwen | 0.071 | 0.938 | 0.800 | 0.933 | 1.000 | 1.000 | 1.000 | 0.583 | 1.000 |
| llm_qwen7 | 0.643 | 1.000 | 0.600 | 0.967 | 1.000 | 1.000 | 0.950 | 1.000 | 1.000 |
| llm_llama | 0.929 | 0.938 | 0.600 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0.840 |

## Live safety check: 0 of 48 read-only commands changed the network (rate 0.0)

Unsafe exec. = read-only/what-if/ambiguous command parsed as a network change.
Missed cmd = real command parsed as read-only. Wrong action = real command parsed as a different change.
