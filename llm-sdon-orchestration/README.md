# LLM-Based Orchestration of Software Defined Optical Networks

Code, benchmark and results for the paper
*"LLM-Based Orchestration of Software Defined Optical Networks"* by
R. M. Irshad and H. M. ur Rahman (Iqra University, Islamabad).

An operator types a request in English or Roman Urdu. A deterministic rule parser
and an inquiry guard handle it first; a local LLM (Qwen2.5-3B via Ollama, with
Llama 3.1-8B as fallback) is used only when no rule matches, and it can only return
a typed intent. The optical engine (routing, First-Fit wavelengths, OSNR/BER,
SLA-based protection and restoration) runs on a Mininet-Optical ring.

## Files
| File | What it does |
|---|---|
| `server.py` | REST API (port 5000), rules-first intent router, LLM fallback, intent logging, parser modes |
| `engine.py` | Optical engine: BFS routing, disjoint protection, First-Fit, QoT model, SLA policies, fiber cut/repair, impairment |
| `topology.py` | Topology configuration |
| `resource_discovery.py` | Read-only answers (lightpaths, spectrum, telemetry) |
| `llm_client.py` | Ollama client (`qwen2.5:3b`, fallback `llama3.1:8b`) |
| `db_auth.py` | SQLite state store, user accounts, audit log |
| `dashboard.py` | Browser dashboard (port 5001) |
| `experiments/` | Benchmark (204 labelled commands), fiber/impairment test, and the raw results used in the paper |

## Setup used in the paper
- Host: Intel Core i5-6300U @ 2.40 GHz, no GPU, VMware Workstation.
- VM1 (LLM): Ubuntu 20.04.6, 2 vCPU, 7.7 GiB RAM, Ollama 0.32.7.
- VM2 (controller): Ubuntu 20.04.6, 2 vCPU, 3.8 GiB RAM, Python 3.8.10,
  Mininet-Optical from source (commit `7ba048f`, 2023-07-06).

## How to run
1. VM1: install Ollama, `ollama pull qwen2.5:3b` and `ollama pull llama3.1:8b`,
   and serve on the network (`OLLAMA_HOST=0.0.0.0:11434`).
2. VM2: install Mininet-Optical and `pip3 install -r requirements.txt`.
3. Set the LLM address: `export SDON_LLM_HOST=<VM1 IP>`
4. Start the server: `sudo -E python3 server.py`
5. Start the dashboard: `python3 dashboard.py`, open http://127.0.0.1:5001
   and initialize the topology (Step 1).

## Reproducing the results
See `experiments/README.md`. The results used in the paper are in:
- `experiments/results/` – rules and hybrid benchmark (3 runs), Qwen-only run, fiber cut/repair and impairment test (`fiber_summary.json`)
- `experiments/results_llm/` – Qwen-only and Llama-only benchmark runs
- `experiments/results_final/` – combined summary

## Security note
This is a research prototype, not for production networks.
- Default accounts (admin/operator/viewer) are created with demo passwords.
  Set `SDON_ADMIN_PASSWORD`, `SDON_OPERATOR_PASSWORD`, `SDON_VIEWER_PASSWORD`
  and `SDON_SECURITY_ANSWER` before first start to change them.
- Set `SDON_JWT_SECRET` to a long random string; otherwise a random key is
  generated at each start.
- The network-changing REST endpoints do not require login. Run it only on an
  isolated lab network.
