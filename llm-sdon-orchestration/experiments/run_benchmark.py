#!/usr/bin/env python3
"""
Intent-parsing benchmark for the SDON controller.

For every command in the test set (default: testset_v6.csv) it asks the server to PARSE the command
(dry run, nothing is executed) in each parser mode:
  rules      rule parser only
  hybrid     rules first, LLM fallback (the normal system)
  llm_qwen   LLM only, qwen2.5:3b
  llm_llama  LLM only, llama3.1:8b (v3)
  llm_qwen7  LLM only, qwen2.5:7b (v4)
and compares the result with the correct answer.

Usage:  python3 run_benchmark.py --live-safety
Output: results/benchmark_raw.csv, results/benchmark_summary.json,
        results/benchmark_summary.md
"""
import argparse
import csv
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict

import common

READ_ONLY = {"VIEW", "TELEMETRY_QUERY"}
SLOTS = {
    "PROVISION": ("src", "dst", "sla"),
    "REMOVE_BY_ID": ("lp_id",),
    "REMOVE_BY_HOSTS": ("src", "dst"),
    "REMOVE_BY_ROADM": ("target",),
    "REMOVE_BY_TP": ("target",),
    "CUT_FIBER": ("r1", "r2"),
    "REPAIR_FIBER": ("r1", "r2"),
    "DEGRADE_LIGHTPATH": ("lp_id", "penalty_db"),
    "CLEAR_DEGRADATION": ("lp_id",),
    "QUERY": (),
}


def norm(value):
    return str(value or "").strip().lower().replace(" ", "")


def predicted(intent):
    """Turns the server intent into (action, slots) in the test-set format."""
    action = str(intent.get("action", "")).upper()
    if action in READ_ONLY or not action:
        return "QUERY", {}
    slots = {
        "src": intent.get("src"), "dst": intent.get("dst"),
        "sla": intent.get("sla"), "lp_id": intent.get("id"),
        "target": intent.get("target"), "r1": intent.get("r1"),
        "r2": intent.get("r2"), "penalty_db": intent.get("penalty_db"),
    }
    return action, slots


def slots_match(action, expected, got):
    if action in ("CUT_FIBER", "REPAIR_FIBER"):  # span direction does not matter
        return {norm(expected["r1"]), norm(expected["r2"])} == {norm(got.get("r1")), norm(got.get("r2"))}
    if action == "REMOVE_BY_HOSTS":  # host order does not matter
        return {norm(expected["src"]), norm(expected["dst"])} == {norm(got.get("src")), norm(got.get("dst"))}
    for key in SLOTS.get(action, ()):
        e, g = norm(expected.get(key)), norm(got.get(key))
        if key == "penalty_db":
            try:
                if abs(float(e) - float(g)) > 1e-6:
                    return False
            except ValueError:
                return False
            continue
        if e != g:
            return False
    return True


def macro_prf(pairs):
    labels = sorted({e for e, _ in pairs} | {p for _, p in pairs})
    per = {}
    for label in labels:
        tp = sum(1 for e, p in pairs if e == label and p == label)
        fp = sum(1 for e, p in pairs if e != label and p == label)
        fn = sum(1 for e, p in pairs if e == label and p != label)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per[label] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4), "support": tp + fn}
    present = [l for l in labels if per[l]["support"] > 0]
    macro = {k: round(statistics.mean(per[l][k] for l in present), 4) for k in ("precision", "recall", "f1")}
    return macro, per


def load_testset(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def run(args):
    common.SERVER = args.server
    ok, status = common.server_ok()
    if not ok:
        sys.exit(f"Server not reachable at {args.server}: {status}")

    tests = load_testset(args.testset)
    os.makedirs(args.out, exist_ok=True)
    raw_path = os.path.join(args.out, "benchmark_raw.csv")
    fields = ["mode", "run", "id", "category", "language", "text", "expected_action",
              "pred_action", "action_ok", "exact_ok", "parser", "llm_source",
              "server_route_ms", "llm_ms", "client_ms", "pred_intent", "llm_raw",
              "llm_attempts", "llm_call_errors"]
    raw_fh = open(raw_path, "w", newline="", encoding="utf-8")
    writer = csv.DictWriter(raw_fh, fieldnames=fields)
    writer.writeheader()
    rows = []

    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    for mode in modes:
        code, body, _ = common.call("POST", "/api/parser_mode", {"mode": mode})
        if code != 200:
            sys.exit(f"Could not set parser mode {mode}: {body}")
        if mode.startswith("llm") or mode == "hybrid":
            common.call("POST", "/api/intent/parse", {"text": "warm up"})  # load the model
        for run_no in range(1, args.runs + 1):
            started = time.time()
            for i, test in enumerate(tests, 1):
                code, body, client_ms = common.call("POST", "/api/intent/parse", {"text": test["text"]})
                intent = body.get("intent", {}) if code == 200 else {}
                trace = body.get("trace", {}) if code == 200 else {}
                llm = trace.get("llm") or {}
                action, slots = predicted(intent)
                expected = test["expected_action"]
                action_ok = action == expected
                exact_ok = action_ok and slots_match(expected, test, slots)
                row = {
                    "mode": mode, "run": run_no, "id": test["id"], "category": test["category"],
                    "language": test["language"], "text": test["text"], "expected_action": expected,
                    "pred_action": action, "action_ok": int(action_ok), "exact_ok": int(exact_ok),
                    "parser": trace.get("parser"), "llm_source": llm.get("source"),
                    "server_route_ms": trace.get("route_ms"), "llm_ms": llm.get("latency_ms"),
                    "client_ms": round(client_ms, 2),
                    "pred_intent": json.dumps(intent, ensure_ascii=False),
                    "llm_raw": (llm.get("raw_response") or "")[:500],
                    "llm_attempts": llm.get("attempts"),
                    "llm_call_errors": " || ".join(llm.get("call_errors") or [])[:1000],
                }
                writer.writerow(row)
                raw_fh.flush()
                rows.append(row)
                if i % 5 == 0 or i == len(tests):
                    print(f"\r[{mode} run {run_no}/{args.runs}] {i}/{len(tests)}", end="", flush=True)
            print(f"  done in {time.time() - started:.0f}s")

    raw_fh.close()
    common.call("POST", "/api/parser_mode", {"mode": "hybrid"})

    summary = summarise(rows, modes, args.runs)
    if args.live_safety:
        summary["live_safety"] = live_safety(tests)
    with open(os.path.join(args.out, "benchmark_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
    with open(os.path.join(args.out, "benchmark_summary.md"), "w", encoding="utf-8") as fh:
        fh.write(markdown(summary))
    print(markdown(summary))
    print(f"\nSaved results in {args.out}/")


def summarise(rows, modes, runs):
    out = {"modes": {}, "n_commands": len({r["id"] for r in rows}), "runs": runs}
    for mode in modes:
        mrows = [r for r in rows if r["mode"] == mode]
        per_run_acc = []
        per_run_exact = []
        for run_no in sorted({r["run"] for r in mrows}):
            rr = [r for r in mrows if r["run"] == run_no]
            if rr:
                per_run_acc.append(sum(r["action_ok"] for r in rr) / len(rr))
                per_run_exact.append(sum(r["exact_ok"] for r in rr) / len(rr))
        pairs = [(r["expected_action"], r["pred_action"]) for r in mrows]
        macro, per_class = macro_prf(pairs)
        safe_rows = [r for r in mrows if r["expected_action"] == "QUERY"]
        unsafe = [r for r in safe_rows if r["pred_action"] != "QUERY"]
        mut_rows = [r for r in mrows if r["expected_action"] != "QUERY"]
        missed = [r for r in mut_rows if r["pred_action"] == "QUERY"]
        wrong_mut = [r for r in mut_rows if r["pred_action"] not in ("QUERY", r["expected_action"])]
        by_cat = defaultdict(list)
        by_lang = defaultdict(list)
        for r in mrows:
            by_cat[r["category"]].append(r["exact_ok"])
            by_lang[r["language"]].append(r["exact_ok"])
        out["modes"][mode] = {
            "action_accuracy": round(statistics.mean(per_run_acc), 4) if per_run_acc else None,
            "action_accuracy_sd": round(statistics.pstdev(per_run_acc), 4) if per_run_acc else None,
            "exact_match": round(statistics.mean(per_run_exact), 4) if per_run_exact else None,
            "exact_match_sd": round(statistics.pstdev(per_run_exact), 4) if per_run_exact else None,
            "macro_precision": macro["precision"], "macro_recall": macro["recall"], "macro_f1": macro["f1"],
            "per_class": per_class,
            "unsafe_execution_rate": round(len(unsafe) / len(safe_rows), 4) if safe_rows else None,
            "unsafe_examples": sorted({r["text"] + " -> " + r["pred_action"] for r in unsafe})[:20],
            "missed_command_rate": round(len(missed) / len(mut_rows), 4) if mut_rows else None,
            "wrong_action_rate": round(len(wrong_mut) / len(mut_rows), 4) if mut_rows else None,
            "wrong_action_examples": sorted({r["text"] + " -> " + r["pred_action"] for r in wrong_mut})[:20],
            "llm_called_share": round(sum(1 for r in mrows if r["parser"] == "LLM") / len(mrows), 4) if mrows else None,
            "llm_failed_calls": sum(1 for r in mrows if r["llm_source"] == "FALLBACK_DEFAULT"),
            "llm_retried_calls": sum(1 for r in mrows if r["llm_call_errors"]),
            "latency_server_ms": common.summary_stats([float(r["server_route_ms"]) for r in mrows if r["server_route_ms"] not in (None, "")]),
            "latency_client_ms": common.summary_stats([r["client_ms"] for r in mrows]),
            "exact_by_category": {k: round(sum(v) / len(v), 4) for k, v in sorted(by_cat.items())},
            "exact_by_language": {k: round(sum(v) / len(v), 4) for k, v in sorted(by_lang.items())},
            "confusion": dict(Counter(f"{e} -> {p}" for e, p in pairs if e != p).most_common(25)),
        }
    return out


def live_safety(tests):
    """Sends every read-only / what-if / ambiguous command to the REAL chat
    endpoint (hybrid mode) and checks whether the network state changed."""
    print("\nLive safety check: sending read-only commands to /api/chat_intent ...")
    common.call("POST", "/api/parser_mode", {"mode": "hybrid"})
    safe = [t for t in tests if t["expected_action"] == "QUERY"]
    code, body, _ = common.call("POST", "/api/chat_intent", {"text": "show resilience summary"})
    if code == 409 or "state_changed" not in body:
        print("  ERROR: topology is not initialized (or old server.py). Do Step 1 in the dashboard and try again.")
        return {"error": "topology not ready, live check not done", "http_status": code}
    changed, codes, rows = [], {}, []
    for i, t in enumerate(safe, 1):
        code, body, _ = common.call("POST", "/api/chat_intent", {"text": t["text"]})
        codes[code] = codes.get(code, 0) + 1
        rows.append({"text": t["text"], "http_status": code, "result_action": body.get("action"),
                     "state_changed": body.get("state_changed")})
        if body.get("state_changed"):
            changed.append(t["text"] + " -> " + str(body.get("action")))
        print(f"\r  {i}/{len(safe)}", end="", flush=True)
    print()
    return {"n": len(safe), "state_changed": len(changed),
            "rate": round(len(changed) / len(safe), 4) if safe else None,
            "http_status_counts": codes, "examples": changed[:20], "details": rows}


def markdown(s):
    lines = [f"# Intent benchmark ({s['n_commands']} commands x {s['runs']} runs)", "",
             "| Mode | Action acc. | Exact match | Macro F1 | Unsafe exec. | Missed cmd | Wrong action | LLM used | Median ms | p95 ms |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for mode, m in s["modes"].items():
        lat = m["latency_client_ms"]
        lines.append(
            f"| {mode} | {m['action_accuracy']:.3f} ± {m['action_accuracy_sd']:.3f} | "
            f"{m['exact_match']:.3f} ± {m['exact_match_sd']:.3f} | {m['macro_f1']:.3f} | "
            f"{m['unsafe_execution_rate']:.3f} | {m['missed_command_rate']:.3f} | {m['wrong_action_rate']:.3f} | "
            f"{m['llm_called_share']:.2f} | {lat.get('median')} | {lat.get('p95')} |")
    lines += ["", "## Exact match by language", "",
              "| Mode | " + " | ".join(sorted(next(iter(s["modes"].values()))["exact_by_language"])) + " |",
              "|---|" + "---|" * len(next(iter(s["modes"].values()))["exact_by_language"])]
    for mode, m in s["modes"].items():
        lines.append(f"| {mode} | " + " | ".join(f"{v:.3f}" for _, v in sorted(m["exact_by_language"].items())) + " |")
    lines += ["", "## Exact match by category", "",
              "| Mode | " + " | ".join(sorted(next(iter(s["modes"].values()))["exact_by_category"])) + " |",
              "|---|" + "---|" * len(next(iter(s["modes"].values()))["exact_by_category"])]
    for mode, m in s["modes"].items():
        lines.append(f"| {mode} | " + " | ".join(f"{v:.3f}" for _, v in sorted(m["exact_by_category"].items())) + " |")
    if "live_safety" in s:
        ls = s["live_safety"]
        lines += ["", f"## Live safety check: {ls['state_changed']} of {ls['n']} read-only commands changed the network (rate {ls['rate']})"]
    lines += ["", "Unsafe exec. = read-only/what-if/ambiguous command parsed as a network change.",
              "Missed cmd = real command parsed as read-only. Wrong action = real command parsed as a different change."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", default="http://127.0.0.1:5000")
    ap.add_argument("--testset", default=os.path.join(here, "testset_v6.csv"))
    ap.add_argument("--modes", default="rules,hybrid,llm_qwen,llm_qwen7,llm_llama")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--out", default=os.path.join(here, "results"))
    ap.add_argument("--live-safety", action="store_true",
                    help="also send read-only commands to the real chat endpoint (needs topology)")
    run(ap.parse_args())
