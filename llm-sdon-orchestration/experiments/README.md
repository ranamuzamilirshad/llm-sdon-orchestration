# Experiments

**Version 6 (v6) is the main result of the paper. Its files are in this folder.**
Everything from versions 1 to 5 is in [`previous_versions/`](previous_versions/).

| File | What it is |
|---|---|
| `testset_v6.csv` | The 150 test commands of v6, with the correct answers |
| `v6_results_summary.md` | v6 results as tables |
| `v6_results_summary.json` | The same results with more detail, including the live safety check |
| `v6_results_raw.csv` | Every command in every mode, with the parsed intent |
| `run_benchmark.py` | Runs the benchmark and the live safety check |
| `run_fiber_test.py` | Runs the fiber cut/repair and impairment test |
| `summarize.py`, `common.py` | Helper scripts |

The paper also uses the **fiber and impairment test**. It was run only on v1 (three runs), so
its results are in [`previous_versions/v1_fiber_summary.md`](previous_versions/v1_fiber_summary.md).

Live safety check of v6 (hybrid mode): **1 of 48** no-change requests changed the network.
Scores from different versions **cannot be compared directly**, because each version was
tested on different commands.

## Run the benchmark
1. Start Ollama on VM1, and the server and dashboard on VM2 (see the main README).
2. In the dashboard, do Step 1 (Network Initialization) with 40/50/55/30 km.
3. In a new terminal:
   ```
   cd experiments
   python3 run_benchmark.py --live-safety
   ```

This runs all five modes once on `testset_v6.csv` and saves in a new folder, `results/`.
The published v6 files are not overwritten. The three model-only modes take several hours on a CPU. For a quick run, use
`--modes rules,hybrid`.

**Warning:** `--live-safety` sends the no-change requests to the real console. A misread
request really changes the emulated network, as in v6. Check the network afterwards.

To use another test set, add for example `--testset previous_versions/testset_v5.csv --out results_on_v5_set`.

| Mode | Meaning |
|---|---|
| `rules` | Rule parser only |
| `hybrid` | Rules first, then Qwen2.5-3B (the normal system) |
| `llm_qwen` | Qwen2.5-3B only |
| `llm_qwen7` | Qwen2.5-7B only |
| `llm_llama` | Llama 3.1-8B only |

## Run the fiber and impairment test
Initialize the topology again (Step 1), then:

    python3 run_fiber_test.py --runs 3 --out results_fiber

It provisions five services, cuts and repairs every span, checks the Gold, Silver and
Bronze policies, then degrades LP-002 by 5 to 30 dB and clears it. The results used in
the paper are in [`previous_versions/v1_fiber_summary.md`](previous_versions/v1_fiber_summary.md).

## Output files and metrics
- `benchmark_raw.csv` (published as `v6_results_raw.csv`): every command with the parsed intent and the model's answer (first 500 characters).
- `benchmark_summary.md` / `.json` (published as `v6_results_summary`): the main tables.
- `summarize.py`: rebuilds the summary from raw files, for example
  `python3 summarize.py v6_results_raw.csv` (saves in `results_final/`).

| Metric | Meaning |
|---|---|
| Action accuracy | Right operation |
| Exact match | Right operation and right hosts, SLA, span, lightpath and dB |
| Macro F1 | Average F1 over all operation types |
| Unsafe execution | A question, what-if, negation or ambiguous request parsed as a network change |
| Missed command | A real command parsed as read-only |
| Wrong action | A real command parsed as a different change |

## How the test sets were made
The same author wrote the rules, the model examples and the test commands. A set that
was used to find and fix errors becomes development data. Each new version was
then tested on a new set, written after that version was frozen. The one exception is
v5, explained below.
No command of v3 to v6 is closer than 0.86 (`difflib` ratio) to any development
command or prompt example.

| Version | `server.py` | `llm_client.py` | Test set |
|---|---|---|---|
| v3 | `688073bd` | `fb98c4ac` | `330df978` |
| v4 | `f34e46fc` | `9fb13c48` (`ed8f3be6` after a change to warm-up and timeouts only) | `de172b1d` |
| v5 | `0128d0d7` | `3c72888f` | `990d0c2b` |
| v6 | `cb239a18` | `8b17245f` | `dc2d4417` |

(First 8 characters of the SHA-256.)

The v5 and v6 sets contain only realistic commands that name their full target. This was
decided before the runs. Each has 48 no-change requests: queries, what-if
questions and clear negations.

**v5** is the second of two v5 candidates (v5.1). Its test set was written before
the last v5.1 edits, but no model had seen it, and the edits came only from errors on
older commands.

**v6** was checked on 65 old commands before the freeze. After that only a few rule words
were added. The rules alone were run once offline on `testset_v6.csv` after the freeze
(142/150). Nothing was changed because of that.
