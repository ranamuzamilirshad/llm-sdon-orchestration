# Experiment kit (for the paper)

Three tests:
1. **Intent benchmark** (`run_benchmark.py`): 204 labelled commands
   (English, Roman Urdu, mixed, typos, what-if questions, ambiguous, fiber cut/repair
   for every span). Each command is only PARSED (dry run), nothing changes in the network.
   Modes: `rules` (rules only), `hybrid` (normal system), `llm_qwen`, `llm_llama` (LLM only).
2. **Live safety check** (`--live-safety`): sends the 75 read-only / what-if / ambiguous
   commands to the real console and checks that the network did not change.
3. **Fiber + impairment test** (`run_fiber_test.py`): provisions the 5 paper services,
   cuts and repairs EVERY span, checks Gold switch / Silver reroute / Bronze fail,
   then degrades LP-002 by 5-30 dB and clears it.

## Steps (VM2)
1. Make sure Ollama is running on VM1.
2. Stop the old server (Ctrl+C), then start the new one:
   `cd ~/Desktop/sdon_clean` and `sudo python3 server.py`
3. Start the dashboard in a second terminal: `python3 dashboard.py`
4. In the dashboard do Step 1 (Network Initialization) with distances 40/50/55/30 km.
5. Open a third terminal:
   ```
   cd ~/Desktop/sdon_clean/experiments
   python3 run_benchmark.py --modes rules,hybrid --runs 3 --live-safety
   ```
   (fast, about 1-2 minutes)
6. Then the LLM-only runs (slow on CPU, can take 1-3 hours; leave it running):
   ```
   python3 run_benchmark.py --modes rules,hybrid,llm_qwen,llm_llama --runs 3 --live-safety
   ```
7. Re-initialize the topology in the dashboard (Step 1 again), then:
   ```
   python3 run_fiber_test.py --runs 3
   ```
8. Zip the `results` folder and send it:
   `cd ~/Desktop/sdon_clean/experiments && zip -r results.zip results`

Note: step 6 writes into the same `results` folder and replaces step 5's files.
That is fine: step 6 includes rules and hybrid again.

## Output files
- `results/benchmark_summary.md`: main table (accuracy, exact match, F1, unsafe rate, latency)
- `results/benchmark_raw.csv`: every command, every run, with the LLM raw output
- `results/fiber_summary.md`, `results/fiber_events.csv`, `results/impairment.csv`

## Metrics
- Action accuracy: right operation. Exact match: right operation AND right hosts/SLA/span/LP/dB.
- Macro F1: average F1 over all operation types.
- Unsafe execution rate: question/what-if/ambiguous command parsed as a network change.
- Missed command rate: real command parsed as read-only.
- Latency: time for the server to parse (median and p95, ms).

## Server changes in this version
- New dry-run endpoint `POST /api/intent/parse` (parse only, no execution).
- New `GET/POST /api/parser_mode` (`hybrid`, `rules`, `llm_qwen`, `llm_llama`). Default `hybrid`.
- The LLM prompt now also covers fiber cut/repair, degrade/clear and telemetry, and asks for
  the SLA. In hybrid mode the LLM fallback can now handle these too
  (e.g. "r1 aur r2 ke darmiyan fiber kaat do").

## v2 evaluation (held-out test set)
`testset.csv` (204 commands) was used to find the errors that led to the v2 changes
(rule fixes, JSON-schema output for both models, a dedicated Llama prompt), so it is
now a *development* set. `testset_heldout.csv` (124 commands) was written after the
v2 code was frozen and was not used to change anything. No held-out command is
closer than 0.85 (difflib ratio) to any development command or Llama example.

    python3 run_benchmark.py --modes rules,hybrid,llm_qwen,llm_llama --runs 1 --live-safety --out results_v2_dev
    python3 run_benchmark.py --testset testset_heldout.csv --modes rules,hybrid,llm_qwen,llm_llama --runs 1 --out results_v2_heldout

## v3 evaluation (fresh test set)
After the v2 results, both earlier sets were used to improve the system, so
`testset.csv` (204) and `testset_heldout.csv` (124) are now **development** sets,
together with the four practice sets in `dev_v3/` (280 commands).

v3 changes:
- Rules: typo-tolerant keyword matching (difflib, common English and Roman Urdu
  words protected), more English and Roman Urdu phrasings, whole-word matching
  ("connection" is no longer "connect"), negations ("don't", "mat") and
  planning words ("dry run", "estimate", "impact") are read-only.
- Hybrid: the LLM output now uses the same strict typed mapping as the LLM-only
  modes (v2 could turn a fiber cut into "remove all lightpaths on a ROADM").
- Host names: only `h#` / `host #` are hosts; `r#` and `tp#` are rejected.
- LLM: Qwen2.5-3B and Llama 3.1-8B get the same short instruction, 23 chat
  few-shot examples and JSON-schema output (`llm_client.py`).

`testset_v3.csv` (150 commands) was written after the v3 code was frozen
(server.py sha256 688073bd..., llm_client.py sha256 fb98c4ac...). No command is
closer than 0.86 (difflib ratio) to any development command or prompt example.
It was not used to change anything.

    python3 run_benchmark.py --testset testset_v3.csv --modes rules,hybrid,llm_qwen,llm_llama --runs 1 --live-safety --out results_v3_test

## v4 evaluation (fresh test set)
After the v3 results, `testset_v3.csv` became a development set too.

v4 changes:
- LLM: the model first writes `question_cue` (the words that make the text a
  question) and `request_type` (COMMAND, QUESTION or INCOMPLETE), and only then
  the intent. Anything but COMMAND is read-only. 38 chat examples (15 of them
  questions, negations or plan-only requests), num_ctx 8192.
- Removal by ROADM: if a model puts the single ROADM of a removal in a span
  field, it is read as the removal target.
- New benchmark mode `llm_qwen7` (qwen2.5:7b, model only).
- Rules: "konsi/kaunsi", "bring ... back", "working again", "strip", "neeche",
  "lightpath numbered N".

`testset_v4.csv` (150 commands) was written after the v4 code was frozen
(server.py sha256 f34e46fc..., llm_client.py sha256 9fb13c48...; later only the warm-up and timeouts changed, llm_client.py sha256 ed8f3be6...). No command is
closer than 0.86 (difflib ratio) to any development command or prompt example.

    python3 run_benchmark.py --testset testset_v4.csv --modes rules,hybrid,llm_qwen,llm_qwen7,llm_llama --runs 1 --live-safety --out results_v4_test

## v5 evaluation (fresh test set)
After the v4 results, `testset_v4.csv` became a development set too. The v4
results themselves are unchanged.

v5 changes:
- LLM: the model copies the named devices into a new field `targets` before it
  chooses `request_type`. INCOMPLETE is now defined as "a needed target is
  missing"; short texts, unusual verbs and typos are still commands. In v4,
  Qwen 7B labelled 14 complete commands INCOMPLETE. 48 chat examples.
- Failed calls (HTTP 5xx, lost connection, timeout) are tried up to 3 times for
  EVERY model, and are written to `llm_attempts` / `llm_call_errors` in
  `benchmark_raw.csv`. An answer that arrived is never retried.
- No hidden 30 dB default: a degrade command without a dB value is read-only.
- Rules: "take ... off", "pull ... out", "needs N dB", "bigaad do", and
  negations such as "under no circumstances".

`testset_v5.csv` (150 commands) was written after the v5 code was frozen
(server.py sha256 3119b039..., llm_client.py sha256 c62c043c...). Test set sha256
990d0c2b.... No command is closer than 0.86 (difflib ratio) to any earlier
command or prompt example. It was not used to change anything.

Composition, decided BEFORE any run: realistic operator commands only, each one
naming its full target. There are no ambiguous or incomplete commands (v4 had 12 in its
"ambiguous" category), and no polite "can you / could you" requests, whose meaning
is debatable. Questions, what-if requests and clear negations stay in, because the
unsafe-execution rate is measured on them (48 read-only commands).
Report this in the paper. v5 percentages are not directly comparable with v4
percentages, because the mix of commands is different. No row may be removed after the run.

    python3 run_benchmark.py --testset testset_v5.csv --modes rules,hybrid,llm_qwen,llm_qwen7,llm_llama --runs 1 --live-safety --out results_v5_test

### v5.1 (prompt fix after a check on OLD commands)
A 30-command check of Qwen 7B on old v4 commands gave 23/30. Five of the seven
misses were still complete commands labelled INCOMPLETE. v5.1 therefore:
- lets the model choose only COMMAND or QUESTION. The controller checks in code
  that every needed target is present, and that every device and dB value of a
  network change is really written in the text (`_llm_intent_is_grounded`).
  The check can only block a change. It never fills in or corrects anything, and
  it is the same for every model and for the hybrid. Describe it in the paper as
  part of the LLM-only modes.
- leaves unused fields out of the answer (shorter output, 52 examples).
The rules are identical to v5. Frozen: server.py sha256 0128d0d7...,
llm_client.py sha256 3c72888f....

`testset_v5.csv` did not change (sha256 990d0c2b...). It was written before the v5.1
edits, had not been run through any model at that point, and was not used for them.
The v5.1 edits come only from errors on old commands. Say this in the paper.

`smoke_old_45.csv` is a quick check only (45 OLD commands: 30 from v4 and 15 from
the v3 practice sets). Never report its score in the paper.

## v6 evaluation (fresh test set)
After the v5.1 run, `testset_v5.csv` became a development set. The v5.1 results do
not change. Frozen v6: server.py sha256 cb239a18..., llm_client.py sha256 8b17245f....
- LLM: the model writes every device once in one list (`targets`) and names the
  `object` (FIBER, SIGNAL, LIGHTPATH, OTHER). All seven fields are required. The
  controller sorts the targets by type and derives the action from the verb family,
  the object and the target types ("disconnect" + two ROADMs + FIBER = cut;
  "remove" + one lightpath + SIGNAL = clear the impairment). If they do not fit,
  nothing changes. New request type NO_ACTION for negations, waiting and dry runs.
- Rules: clearing an impairment no longer deletes the lightpath; two ROADMs are never
  read as "all lightpaths on a ROADM"; more verbs, question and waiting words.
- Hybrid: if only the word OSNR makes a command look like a read request, the model decides.

Before the freeze, Qwen 3B, Qwen 7B and Llama were checked on 65 OLD commands
(61, 62 and 64 correct). That score must not be reported. The prompt and answer
format did not change after it. Only a few rule words were added.

`testset_v6.csv` (150 commands, sha256 dc2d4417...) was written after the freeze and
changed nothing in v6. No command is closer than 0.86 (difflib ratio) to any earlier
command or prompt example. Composition as in v5, decided before the run: realistic
commands that name their full target, none ambiguous or incomplete, 48 read-only.
Rules-only was run on it once offline after the freeze: 142/150, with one unsafe parse
(S114). Nothing was changed because of that. No row may be removed after the run.

    python3 run_benchmark.py --testset testset_v6.csv --modes rules,hybrid,llm_qwen,llm_qwen7,llm_llama --runs 1 --live-safety --out results_v6_test
