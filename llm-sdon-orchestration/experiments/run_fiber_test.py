#!/usr/bin/env python3
"""
Fiber-cut, repair and impairment test for the SDON controller.

Each run:
 1. removes all lightpaths and provisions the paper's 5 services
    (2 Gold, 2 Silver, 1 Bronze) through the chat endpoint;
 2. for EVERY ring span: cuts it, records every lightpath, repairs it,
    records again (with timings), and checks the SLA behaviour:
      Gold  : switches to its protection path (or stays up if only the
              protection path was hit)
      Silver: is restored on a new path
      Bronze: fails (best effort, no restoration)
      not affected: unchanged
 3. impairment sweep on LP-002: 5..30 dB penalty, records OSNR, BER,
    status, health and alarms, then clears it.

Needs: server running and topology initialized from the dashboard.
Usage:  python3 run_fiber_test.py --runs 3
Output: results/fiber_events.csv, results/impairment.csv,
        results/fiber_summary.json, results/fiber_summary.md
"""
import argparse
import csv
import json
import os
import re
import sys
import time

import common

SERVICES = [
    "Provision Gold SLA from h1 to h35",
    "Establish Silver SLA h2 to h25",
    "Connect h12 to h32 with Silver SLA",
    "Create Bronze SLA h5 to h15",
    "Establish Gold SLA h22 to h38",
]
PENALTIES = [5, 10, 12, 15, 20, 25, 30]
BAD = {"FAILED", "DOWN"}


def rnum(name):
    digits = re.sub(r"\D", "", str(name))
    return int(digits) if digits else None


def spans_of(path):
    nums = [rnum(n) for n in (path or []) if rnum(n) is not None]
    return {tuple(sorted(p)) for p in zip(nums, nums[1:]) if p[0] != p[1]}


def lightpaths():
    _, body, _ = common.call("GET", "/api/lightpaths")
    return {p["id"]: p for p in body.get("paths", [])}


def links():
    _, body, _ = common.call("GET", "/api/links")
    items = body.get("links", body if isinstance(body, list) else [])
    return [(rnum(l["src"]), rnum(l["dst"]), l.get("status")) for l in items]


def chat(text):
    code, body, ms = common.call("POST", "/api/chat_intent", {"text": text})
    return code, body, round(ms, 2)


def reset_and_provision():
    for lp_id in list(lightpaths()):
        common.call("POST", "/api/remove", {"id": lp_id})
    for a, b, status in links():  # repair anything left cut
        if status != "UP":
            chat(f"Restore fiber between r{a} and r{b}")
    created = []
    for cmd in SERVICES:
        code, body, _ = chat(cmd)
        lp = body.get("lightpath") or {}
        created.append(lp.get("id"))
        if code != 200 or not lp:
            print(f"  WARNING: '{cmd}' did not provision: {body.get('message') or body.get('error')}")
    return created


def active_path(lp):
    return lp.get("roadm_path") or []


def judge(lp_before, lp_after, span):
    sla = str(lp_before.get("sla", "")).upper()
    work = lp_before.get("working_roadm_path") or active_path(lp_before)
    prot = lp_before.get("protection_roadm_path") or []
    on_working = span in spans_of(active_path(lp_before))
    on_protection = span in spans_of(prot)
    status = str(lp_after.get("status", "")).upper()
    role = str(lp_after.get("active_path_role", "")).upper()
    moved = active_path(lp_after) != active_path(lp_before)
    if not on_working and not on_protection:
        return "not_affected", (status not in BAD and not moved)
    if not on_working:
        return "protection_only", status not in BAD and not moved
    if sla == "GOLD":
        return "gold_switch", status not in BAD and role == "PROTECTION" and span not in spans_of(active_path(lp_after))
    if sla == "SILVER":
        return "silver_reroute", status not in BAD and moved and span not in spans_of(active_path(lp_after))
    if sla == "BRONZE":
        return "bronze_fail", status in BAD
    return "unknown", False


def fiber_run(run_no, writer):
    created = reset_and_provision()
    rows = []
    for a, b, _ in links():
        span = tuple(sorted((a, b)))
        before = lightpaths()
        code_c, body_c, ms_c = chat(f"Sever fiber between r{a} and r{b}")
        after_cut = lightpaths()
        code_r, body_r, ms_r = chat(f"Restore fiber between r{a} and r{b}")
        after_rep = lightpaths()
        for lp_id, lp in before.items():
            lc = after_cut.get(lp_id, {})
            lr = after_rep.get(lp_id, {})
            case, passed = judge(lp, lc, span)
            row = {
                "run": run_no, "span": f"r{a}-r{b}", "lp_id": lp_id, "sla": lp.get("sla"),
                "case": case, "pass": int(passed),
                "cut_action": body_c.get("action"), "cut_ms": ms_c,
                "cut_parser": body_c.get("parser"),
                "path_before": "-".join(map(str, active_path(lp))),
                "status_after_cut": lc.get("status"), "role_after_cut": lc.get("active_path_role"),
                "path_after_cut": "-".join(map(str, active_path(lc))),
                "osnr_before": lp.get("osnr"), "osnr_after_cut": lc.get("osnr"),
                "repair_action": body_r.get("action"), "repair_ms": ms_r,
                "status_after_repair": lr.get("status"), "role_after_repair": lr.get("active_path_role"),
                "path_after_repair": "-".join(map(str, active_path(lr))),
                "back_on_original_path": int(active_path(lr) == active_path(lp)),
                "cut_message": (body_c.get("message") or body_c.get("error") or "")[:200],
            }
            writer.writerow(row)
            rows.append(row)
        print(f"  run {run_no} span r{a}-r{b}: cut={body_c.get('action')} repair={body_r.get('action')}")
    return created, rows


def impairment_run(run_no, writer, lp_id="LP-002"):
    rows = []
    lps = lightpaths()
    if lp_id not in lps:
        lp_id = next((k for k, v in lps.items() if str(v.get("sla")).upper() == "SILVER"), None)
    if not lp_id:
        print("  no Silver lightpath for the impairment test")
        return rows
    base = lps[lp_id]
    for pen in PENALTIES:
        code, body, ms = chat(f"Degrade {lp_id} by {pen} dB")
        lp = lightpaths().get(lp_id, {})
        _, alarms, _ = common.call("GET", "/api/alarms")
        code2, body2, ms2 = chat(f"Clear degradation on {lp_id}")
        lp_clear = lightpaths().get(lp_id, {})
        row = {
            "run": run_no, "lp_id": lp_id, "penalty_db": pen,
            "osnr_before": base.get("osnr"), "osnr_degraded": lp.get("osnr"),
            "raw_osnr": lp.get("raw_osnr_db"), "ber_degraded": lp.get("ber"),
            "status_degraded": lp.get("status"), "health_degraded": lp.get("path_health"),
            "active_alarms": (alarms.get("summary") or {}).get("active"),
            "degrade_action": body.get("action"), "degrade_ms": ms,
            "osnr_after_clear": lp_clear.get("osnr"), "status_after_clear": lp_clear.get("status"),
            "clear_action": body2.get("action"), "clear_ms": ms2,
        }
        writer.writerow(row)
        rows.append(row)
    print(f"  run {run_no}: impairment sweep on {lp_id} done")
    return rows


def main(args):
    common.SERVER = args.server
    ok, status = common.server_ok()
    if not ok:
        sys.exit(f"Server not reachable at {args.server}: {status}")
    if not status.get("topology_ready", True) or not links():
        sys.exit("Topology is not initialized. Do Step 1 in the dashboard first.")
    common.call("POST", "/api/parser_mode", {"mode": "hybrid"})
    os.makedirs(args.out, exist_ok=True)

    fiber_fields = ["run", "span", "lp_id", "sla", "case", "pass", "cut_action", "cut_ms", "cut_parser",
                    "path_before", "status_after_cut", "role_after_cut", "path_after_cut", "osnr_before",
                    "osnr_after_cut", "repair_action", "repair_ms", "status_after_repair",
                    "role_after_repair", "path_after_repair", "back_on_original_path", "cut_message"]
    imp_fields = ["run", "lp_id", "penalty_db", "osnr_before", "osnr_degraded", "raw_osnr", "ber_degraded",
                  "status_degraded", "health_degraded", "active_alarms", "degrade_action", "degrade_ms",
                  "osnr_after_clear", "status_after_clear", "clear_action", "clear_ms"]
    all_fiber, all_imp = [], []
    with open(os.path.join(args.out, "fiber_events.csv"), "w", newline="") as f1, \
         open(os.path.join(args.out, "impairment.csv"), "w", newline="") as f2:
        w1 = csv.DictWriter(f1, fieldnames=fiber_fields); w1.writeheader()
        w2 = csv.DictWriter(f2, fieldnames=imp_fields); w2.writeheader()
        for run_no in range(1, args.runs + 1):
            print(f"Run {run_no}/{args.runs}")
            _, rows = fiber_run(run_no, w1)
            all_fiber += rows
            all_imp += impairment_run(run_no, w2)
            f1.flush(); f2.flush()

    summary = {"runs": args.runs, "cases": {}}
    for case in sorted({r["case"] for r in all_fiber}):
        rr = [r for r in all_fiber if r["case"] == case]
        summary["cases"][case] = {"n": len(rr), "passed": sum(r["pass"] for r in rr),
                                  "rate": round(sum(r["pass"] for r in rr) / len(rr), 4)}
    cuts = {(r["run"], r["span"]): r for r in all_fiber}.values()
    summary["cut_command_ms"] = common.summary_stats([r["cut_ms"] for r in cuts])
    summary["repair_command_ms"] = common.summary_stats([r["repair_ms"] for r in cuts])
    summary["cut_commands_recognised"] = sum(1 for r in cuts if r["cut_action"] == "FIBER_CUT")
    summary["repair_commands_recognised"] = sum(1 for r in cuts if r["repair_action"] in ("FIBER_REPAIRED", "RECOVERED"))
    summary["span_runs"] = len(list(cuts))
    summary["impairment"] = all_imp
    with open(os.path.join(args.out, "fiber_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)

    md = [f"# Fiber-event test ({args.runs} runs, every span)", "",
          f"Cut commands recognised: {summary['cut_commands_recognised']}/{summary['span_runs']}, "
          f"repair commands recognised: {summary['repair_commands_recognised']}/{summary['span_runs']}", "",
          "| Case | Passed | Total | Rate |", "|---|---|---|---|"]
    for case, c in summary["cases"].items():
        md.append(f"| {case} | {c['passed']} | {c['n']} | {c['rate']:.3f} |")
    md += ["", f"Cut command time (ms): {summary['cut_command_ms']}",
           f"Repair command time (ms): {summary['repair_command_ms']}", "",
           "## Impairment sweep (run 1)", "",
           "| Penalty dB | OSNR before | OSNR degraded | BER | Status | Health | Active alarms | OSNR after clear |",
           "|---|---|---|---|---|---|---|---|"]
    for r in [r for r in all_imp if r["run"] == 1]:
        md.append(f"| {r['penalty_db']} | {r['osnr_before']} | {r['osnr_degraded']} | {r['ber_degraded']} | "
                  f"{r['status_degraded']} | {r['health_degraded']} | {r['active_alarms']} | {r['osnr_after_clear']} |")
    text = "\n".join(md) + "\n"
    with open(os.path.join(args.out, "fiber_summary.md"), "w") as fh:
        fh.write(text)
    print(text)
    print(f"Saved results in {args.out}/")


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", default="http://127.0.0.1:5000")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(here, "results"))
    main(ap.parse_args())
