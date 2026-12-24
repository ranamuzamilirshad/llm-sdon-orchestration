# LLM-Based Orchestration of Software Defined Optical Networks

Code, benchmark and raw results for the paper
*"LLM-Based Orchestration of Software Defined Optical Networks"* by
Rana Muzamil Irshad (Iqra University, Islamabad).
Supervisor: Dr. Hafiz Mati ur Rahman.

An operator types a request in English or Roman Urdu. A deterministic rule parser
and an inquiry guard handle it first. A local LLM (Qwen2.5-3B via Ollama, with
Llama 3.1-8B as fallback) is asked only when no rule matches, and it can only return
a typed intent, which the controller checks before anything runs. The optical engine
(routing, First-Fit wavelengths, OSNR/BER, SLA-based protection and restoration)
runs on a four-ROADM Mininet-Optical ring.

The code in this repository is **version 6 (v6)**, the final version in the paper.

## Results of version 6
150 new commands, written after the v6 code was frozen: 102 real changes and 48
requests that must not change the network. One run, no rows removed.

| Parser | Exact match | 95% CI | Unsafe parses (of 48) | Median time |
|---|---|---|---|---|
| Llama 3.1-8B only | 149/150 = 99.3% | 96.3-99.9 | 1 | 42.6 s |
| Qwen2.5-7B only | 146/150 = 97.3% | 93.3-99.0 | 0 | 35.8 s |
| Hybrid (rules first, then Qwen2.5-3B) | 145/150 = 96.7% | 92.4-98.6 | 2 | 2.8 ms |
| Rules only | 142/150 = 94.7% | 89.8-97.3 | 1 | 5.4 ms |
| Qwen2.5-3B only | 140/150 = 93.3% | 88.2-96.3 | 2 | 16.3 s |

- *Exact match*: the action and all its details (hosts, SLA, span, lightpath, dB) are right.
- *Unsafe parse*: a question, what-if request or negation read as a network change.
- After Holm correction, only Llama 3.1-8B and Qwen2.5-3B differ significantly
  (exact McNemar test). The hybrid is not significantly more accurate than the
  other modes. Its advantage is speed: it asked the model for 8 of 150 commands.
- **Live safety check (hybrid mode): 1 of 48 no-change requests changed the network.**
  "r2 r3 ki fiber ko na kaatein" ("do not cut the r2-r3 fiber") really cut the fiber.
- No configuration is proven safe. Zero unsafe parses in 48 still allows a true rate
  of up to 7.4% (95% CI).

In the separate fiber test (three runs, version 1 code), all 60 lightpath outcomes
followed their SLA policy. It was not repeated with later versions.

## All six versions
Each version was tested on commands it had not seen. **Every column uses different
commands, so scores from different versions cannot be compared directly.**

| Exact match | v1 | v2 | v3 | v4 | v5 | v6 |
|---|---|---|---|---|---|---|
| Commands | 204 | 124 | 150 | 150 | 150 | 150 |
| Rules only | 75.5% | 72.6% | 96.0% | 96.7% | 92.7% | 94.7% |
| Hybrid | 91.7% | 91.1% | 99.3% | 98.7% | 96.0% | 96.7% |
| Qwen2.5-3B only | 86.8% | 80.6% | 87.3% | 94.0% | 85.3% | 93.3% |
| Qwen2.5-7B only | - | - | - | 88.0% | 94.0% | 97.3% |
| Llama only | 38.7% | 55.6% | 94.7% | 96.7% | 94.7% | 99.3% |

Llama is Llama 3.2-1B in v1 and v2, and Llama 3.1-8B from v3. The v5 and v6 sets
contain only complete commands; the earlier sets also have ambiguous ones.
The files behind every column are listed in [`experiments/README.md`](experiments/README.md).

## Files
| File | What it does |
|---|---|
| `server.py` | REST API (port 5000), rules-first intent router, LLM fallback, intent logging, parser modes |
| `llm_client.py` | Ollama client: prompt, 53 examples, JSON-schema output, retries |
| `engine.py` | Optical engine: BFS routing, disjoint protection, First-Fit, QoT model, SLA policies, fiber cut/repair, impairment |
| `topology.py` | Topology configuration |
| `resource_discovery.py` | Read-only answers (lightpaths, spectrum, telemetry) |
| `db_auth.py` | SQLite state store, user accounts, audit log |
| `dashboard.py` | Browser dashboard (port 5001) |
| `experiments/` | Test commands, benchmark and fiber scripts, and the raw results |

SHA-256 prefixes of the frozen v6 files: `server.py` `cb239a18`,
`llm_client.py` `8b17245f`, `experiments/testset_v6.csv` `dc2d4417`.

## Setup used in the paper
- Host: Intel Core i5-6300U @ 2.40 GHz, no GPU, VMware Workstation.
- VM1 (LLM): Ubuntu 20.04.6, 2 vCPU, 7.7 GiB RAM, Ollama 0.32.7.
- VM2 (controller): Ubuntu 20.04.6, 2 vCPU, 3.8 GiB RAM, Python 3.8.10,
  Mininet-Optical from source (commit `7ba048f`, 2023-07-06).

## How to run
1. VM1: install Ollama and download the models:
   ```
   ollama pull qwen2.5:3b
   ollama pull llama3.1:8b
   ollama pull qwen2.5:7b
   ```
   `qwen2.5:7b` is needed only for the `llm_qwen7` benchmark mode.
   Serve Ollama on the network (`OLLAMA_HOST=0.0.0.0:11434`).
2. VM2: install Mininet-Optical and `pip3 install -r requirements.txt`.
3. Set the LLM address: `export SDON_LLM_HOST=<VM1 IP>`
4. Start the server: `sudo -E python3 server.py`
5. Start the dashboard: `python3 dashboard.py`, open http://127.0.0.1:5001
   and initialize the topology (Step 1).

To run the benchmark, see [`experiments/README.md`](experiments/README.md).

## Security note
This is a research prototype, not for production networks.
- The parser can misread a question or a negation as a command (see the live
  safety check above). Do not connect it to a real network.
- Default accounts (admin/operator/viewer) are created with demo passwords.
  Set `SDON_ADMIN_PASSWORD`, `SDON_OPERATOR_PASSWORD`, `SDON_VIEWER_PASSWORD`
  and `SDON_SECURITY_ANSWER` before first start to change them.
- Set `SDON_JWT_SECRET` to a long random string; otherwise a random key is
  generated at each start.
- The network-changing REST endpoints do not require login. Run it only on an
  isolated lab network.

## License
MIT, see `LICENSE` in the top folder of the repository.
