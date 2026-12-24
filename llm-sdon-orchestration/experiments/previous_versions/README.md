# Previous versions (1 to 5)

Test commands and results of the earlier versions of the system. The main result of the
paper is version 6, in the [folder above](../).

| Version | Test commands | Results | Live safety check (hybrid) |
|---|---|---|---|
| v1 | `testset.csv` (204) | `v1_results_final_*` (tables), `v1_results_part1_*`, `v1_results_part2_*` | not included, see below |
| v2 | `testset_heldout.csv` (124) | `v2_results_heldout_*` | not run on this set |
| v2, on its development set | `testset.csv` (204) | `v2_results_dev_*` | 0 of 75 |
| v3 | `testset_v3.csv` (150) | `v3_results_*` | 1 of 52 |
| v4 | `testset_v4.csv` (150) | `v4_results_*` | 0 of 52 |
| v5 | `testset_v5.csv` (150) | `v5_results_*` | 0 of 48 |

For each version, `..._summary.md` has the tables, `..._summary.json` more detail, and
`..._raw.csv` every single command.

## Fiber and impairment test (used in the paper)
Run on v1, three runs: `v1_fiber_summary.md` (tables), `v1_fiber_summary.json` and
`v1_fiber_events.csv`. All 60 lightpath outcomes followed their SLA policy.

## Notes
- v1 part 1 has rules and hybrid (3 runs) and Qwen; part 2 has the model-only runs.
  To rebuild the v1 table, run this in the folder above:
  `python3 summarize.py previous_versions/v1_results_part1_raw.csv previous_versions/v1_results_part2_raw.csv`
- `v2_results_dev_*` is optimistic, because v2 was improved using those 204 commands.
- Scores from different versions **cannot be compared directly**: each version was
  tested on different commands, and the v5 and v6 sets have no ambiguous commands.
- Only the v6 code is in this repository. Results of earlier versions came from
  earlier code, so running `testset_v3.csv` now gives v6 results, not v3 results.
- In v4, "Under no circumstances delete LP-010" was sent as a removal. Nothing
  changed only because LP-010 did not exist, so it is not counted in the 0 of 52.
- `dev_practice_1.csv` to `dev_practice_7.csv` are practice sets used during
  development (1-4 for v3, 5-7 for v6). They are not test results.
- `make_testset.py` is the script that wrote `testset.csv`.

Runs that are not in this repository, because they are not valid results or are not reported:
- a v1 live safety check that was not valid (repeated with v2);
- a first v3 run in which every Qwen call failed because the model was not
  installed; it was stopped after 110 Llama commands and the full run was repeated;
- short checks of v5 and v6 on 30 to 65 old commands before the full runs.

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
