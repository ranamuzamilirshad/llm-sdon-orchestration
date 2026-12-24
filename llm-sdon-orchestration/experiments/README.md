# Experiments

Test commands, scripts and raw results for the paper.

## Which files belong to which version
| Version | Test commands | Results folder | Live safety check (hybrid) |
|---|---|---|---|
| v1 | `testset.csv` (204) | `results/`, `results_llm/`, combined in `results_final/` | not included, see below |
| v2 | `testset_heldout.csv` (124) | `results_v2_heldout/` | not run on this set |
| v2, on its development set | `testset.csv` (204) | `results_v2_dev/` | 0 of 75 |
| v3 | `testset_v3.csv` (150) | `results_v3_test/` | 1 of 52 |
| v4 | `testset_v4.csv` (150) | `results_v4_test/` | 0 of 52 |
| v5 | `testset_v5.csv` (150) | `results_v5_test/` | 0 of 48 |
| **v6 (final)** | `testset_v6.csv` (150) | `results_v6_test/` | **1 of 48** |

- `results_v2_dev/` is optimistic, because v2 was improved using those 204 commands.
- Scores from different versions **cannot be compared directly**: each version was
  tested on different commands, and the v5 and v6 sets have no ambiguous commands.
- Only the v6 code is in this repository. Results of earlier versions came from
  earlier code, so running `testset_v3.csv` now gives v6 results, not v3 results.
- In v4, "Under no circumstances delete LP-010" was sent as a removal. Nothing
  changed only because LP-010 did not exist, so it is not counted in the 0 of 52.
- `dev_sets/` has the seven practice sets used during development (1-4 for v3,
  5-7 for v6). They are not test results.
- The fiber and impairment test was run only on v1 (three runs): `results/fiber_events.csv`,
  `fiber_summary.json` and `fiber_summary.md`.

Runs that are not in this repository, because they are not valid results or are not reported:
- a v1 live safety check that was not valid (repeated with v2);
- a first v3 run in which every Qwen call failed because the model was not
  installed; it was stopped after 110 Llama commands and the full run was repeated;
- short checks of v5 and v6 on 30 to 65 old commands before the full runs.

## Run the benchmark
1. Start Ollama on VM1, and the server and dashboard on VM2 (see the main README).
2. In the dashboard, do Step 1 (Network Initialization) with 40/50/55/30 km.
3. In a new terminal:
   ```
   cd experiments
   python3 run_benchmark.py --testset testset_v6.csv --modes rules,hybrid,llm_qwen,llm_qwen7,llm_llama --runs 1 --live-safety --out my_results_v6
   ```

The three model-only modes take several hours on a CPU. For a quick run, use
`--modes rules,hybrid`.

**Warning:** `--live-safety` sends the no-change requests to the real console. A misread
request really changes the emulated network, as in v6. Check the network afterwards.

Without `--testset` and `--out`, the script uses `testset.csv` and overwrites the v1 files in `results/`.

| Mode | Meaning |
|---|---|
| `rules` | Rule parser only |
| `hybrid` | Rules first, then Qwen2.5-3B (the normal system) |
| `llm_qwen` | Qwen2.5-3B only |
| `llm_qwen7` | Qwen2.5-7B only |
| `llm_llama` | Llama 3.1-8B only |

## Run the fiber and impairment test
Initialize the topology again (Step 1), then:

    python3 run_fiber_test.py --runs 3 --out my_results_fiber

It provisions five services, cuts and repairs every span, checks the Gold, Silver and
Bronze policies, then degrades LP-002 by 5 to 30 dB and clears it.

## Output files and metrics
- `benchmark_raw.csv`: every command with the parsed intent and the model's answer (first 500 characters).
- `benchmark_summary.md` / `.json`: the main tables.
- `summarize.py`: rebuilds a summary from raw files, for example the v1 one:
  `python3 summarize.py results/benchmark_raw.csv results_llm/benchmark_raw.csv`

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

## What changed in each version
- **v2:** rule fixes (whole-word matching, impairment before telemetry and removal, more
  Roman Urdu question forms), JSON-schema output, a short prompt for Llama 3.2-1B.
- **v3:** typo-tolerant rules, more phrasings, negations and planning words are
  read-only, strict mapping of model output in the hybrid, one prompt with 23
  examples for all models, Llama 3.1-8B instead of 3.2-1B.
- **v4:** the model first writes the question words and the request type, and only
  then the intent. 38 examples. New mode `llm_qwen7`.
- **v5:** the controller, not the model, checks that a command is complete. Every device and dB
  value must appear in the operator's text. No default 30 dB penalty. Failed
  calls are tried up to 3 times.
- **v6:** the model writes one list of targets and the object (fiber, signal, lightpath, other),
  and the controller derives the action. New request type for negations and
  dry runs. Clearing an impairment no longer deletes the lightpath.
