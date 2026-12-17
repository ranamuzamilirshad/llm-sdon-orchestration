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
