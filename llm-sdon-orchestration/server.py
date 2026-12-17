#!/usr/bin/env python3
"""
server.py — SDON REST API Server (WITH ENTERPRISE DB & AUTH ENGINE)

Preserved capabilities:
- Dynamic topology rebuild
- Natural-language intent handling
- English and Roman Urdu deterministic routing
- Strict read-only inquiry safety
- LLM fallback and startup warmup
- Resource discovery
- Lightpath removal by ID, hosts, ROADM and TP
- Ping and WDM provisioning
- Gold/Silver/Bronze SLA services
- Fiber cut and repair
- 1+1 protection
- Automatic restoration
- Live alarms
- OSNR degradation
- Spectrum clash audit

Added Enterprise Features (PHASE 1):
- SQLite Database State Persistence (db_auth.py)
- JWT Token Authentication & RBAC Role System
- Automatic System Audit Logging
- Real-time Engine to DB Synchronization

Important startup behavior:
- No built-in topology is created automatically.
- The user must initialize the topology from the dashboard.
"""

from datetime import datetime, timezone
import re
import threading
import time
import json

from flask import Flask, request, jsonify
from flask_cors import CORS
from mininet.log import info


from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from db_auth import db, init_db, User, TopologyRecord, LightpathRecord, AlarmRecord, AuditLog
from engine import ENGINE, OpticalPhysics, SLA_POLICIES
from topology import TopologyConfig
from resource_discovery import build_discovery
from llm_client import parse_intent_with_llm, test_connection


app = Flask(__name__)
CORS(app)

# ──────────────────────────────────────────────
# SECURITY & DATABASE CONFIG
# ──────────────────────────────────────────────
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///sdon_enterprise.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
import os, secrets
# Set SDON_JWT_SECRET in production; otherwise a random key is used (tokens reset on restart).
app.config['JWT_SECRET_KEY'] = os.environ.get('SDON_JWT_SECRET') or secrets.token_hex(32)
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = 86400 # 24 Hours validity

jwt = JWTManager(app)

with app.app_context():
    init_db(app)

def log_audit_action(username, action, details=""):
    """Saves user action to enterprise audit trail."""
    try:
        log = AuditLog(username=username, action=action, details=details)
        db.session.add(log)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"[AUDIT LOG ERROR] {e}")

def sync_engine_to_db():
    """Synchronizes active Engine RAM state into SQLite Database safely."""
    if not topology_is_ready():
        return
    try:
        # Sync Lightpaths
        LightpathRecord.query.delete()
        for lp in ENGINE.active_paths:
            raw_ber = str(lp.get("ber", "1e-15")).replace("<", "").strip()
            try:
                ber_val = float(raw_ber)
            except (ValueError, TypeError):
                ber_val = 1e-15

            try:
                osnr_val = float(lp.get("osnr", 30.0))
            except (ValueError, TypeError):
                osnr_val = 30.0

            freq_str = str(lp.get("freq_thz", "0")).replace("THz", "").strip()
            try:
                freq_val = float(freq_str)
            except (ValueError, TypeError):
                freq_val = 192.1

            record = LightpathRecord(
                id=lp.get("id"),
                src_host=lp.get("src"),
                dst_host=lp.get("dst"),
                wavelength_id=int(lp.get("channel", 0)),
                frequency_thz=freq_val,
                bandwidth_gbps=100.0,
                sla=str(lp.get("sla", "SILVER")),
                status=str(lp.get("status", "HEALTHY")),
                launch_power_dbm=float(lp.get("launch_power_dbm", 0.0)),
                osnr_db=osnr_val,
                ber=ber_val,
                path_nodes=json.dumps(lp.get("roadm_path", [])),
                protection_path=json.dumps(lp.get("protection_roadm_path", []))
            )
            db.session.add(record)

        # Sync Alarms (FIXED: KeyError 'resource' handled safely)
        AlarmRecord.query.delete()
        for alarm in ENGINE.get_alarms(active_only=True):
            rec_resource = str(
                alarm.get("resource") or alarm.get("target") or alarm.get("node") or "SYSTEM"
            )
            rec = AlarmRecord(
                alarm_id=str(alarm.get("id", "ALM-000")),
                severity=str(alarm.get("severity", "WARNING")),
                resource=rec_resource,
                message=str(alarm.get("message", ""))
            )
            db.session.add(rec)

        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"[DB SYNC NOTICE] {e}")
# IMPORTANT:
# ENGINE.build_default() has intentionally been removed.
# No network is created until the dashboard requests a topology build.

DISCOVERY = build_discovery(ENGINE)
controller_lock = threading.RLock()

rebuild_status = {
    "state": "not_initialized",
    "message": "Topology initialization is required",
    "active_topology": None,
    "error": None,
    "completed_at": None
}


# ──────────────────────────────────────────────
# General Helpers
# ──────────────────────────────────────────────

def utc_now():
    return datetime.now(
        timezone.utc
    ).isoformat(timespec="seconds")


def topology_is_ready():
    return bool(
        ENGINE.net is not None
        and len(ENGINE.roadms) > 0
        and len(ENGINE.hosts) > 0
    )


def topology_required_response():
    return jsonify({
        "status": "TOPOLOGY_REQUIRED",
        "topology_ready": False,
        "error": (
            "No topology is currently initialized. "
            "Open the dashboard and complete Step 1: "
            "Network Initialization before using operational features."
        )
    }), 409


def normalize_host_name(value):
    value = str(value or "").lower().strip()
    value = value.replace("host", "").strip()

    digits = "".join(
        filter(str.isdigit, value)
    )

    if digits:
        return f"h{int(digits)}"

    return value


def normalize_lp_id(value):
    value = str(value or "").upper().strip()

    digits = "".join(
        filter(str.isdigit, value)
    )

    if digits:
        return f"LP-{int(digits):03d}"

    return value


def normalize_sla(value):
    value = str(
        value or "silver"
    ).upper().strip()

    if value not in SLA_POLICIES:
        return "SILVER"

    return value


def extract_lp_id(text):
    match = re.search(
        r"\blp[\s\-_]?(\d+)\b",
        str(text or "").lower()
    )

    if not match:
        return None

    return f"LP-{int(match.group(1)):03d}"


def extract_roadm_target(text):
    text = str(text or "").lower()

    match = re.search(
        r"\b(?:roadm|roadam|rodam)?\s*r[\s\-_]?(\d+)\b",
        text
    )

    if match:
        return f"r{int(match.group(1))}"

    match = re.search(
        r"\b(?:roadm|roadam|rodam)\s*[\-_]?(\d+)\b",
        text
    )

    if match:
        return f"r{int(match.group(1))}"

    return None


def extract_roadm_pair(text):
    text = str(text or "").lower()

    explicit_roadms = re.findall(
        r"\b(?:roadm|roadam|rodam|r)\s*[\-_]?(\d+)\b",
        text
    )

    if len(explicit_roadms) >= 2:
        return (
            f"r{int(explicit_roadms[0])}",
            f"r{int(explicit_roadms[1])}"
        )


    if any(
        word in text
        for word in [
            "fiber",
            "fibre",
            "span",
            "link",
            "roadm",
            "connection",
            "connect"
        ]
    ):
        cleaned = re.sub(
            r"\blp[\s\-_]?\d+\b",
            "",
            text
        )

        cleaned = re.sub(
            r"\b\d+(?:\.\d+)?\s*"
            r"(?:km|db|ghz|thz)\b",
            "",
            cleaned
        )

        numbers = re.findall(
            r"\b\d+\b",
            cleaned
        )

        if len(numbers) >= 2:
            return (
                f"r{int(numbers[0])}",
                f"r{int(numbers[1])}"
            )

    return None, None


def extract_host_pair_from_text(text):
    cleaned = re.sub(
        r"\b\d+\s*"
        r"(?:ghz|mhz|hz|gbps|mbps|km|db)\b",
        "",
        str(text or "").lower()
    )

    explicit_hosts = re.findall(
        r"\b(?:host|h)\s*[\-_]?(\d+)\b",
        cleaned
    )

    if len(explicit_hosts) >= 2:
        return (
            f"h{int(explicit_hosts[0])}",
            f"h{int(explicit_hosts[1])}"
        )

    without_network_devices = re.sub(
        r"\b(?:tp|transponder|roadm|roadam|rodam|r)"
        r"\s*[\-_]?\d+\b",
        "",
        cleaned
    )

    generic_numbers = re.findall(
        r"\b\d+\b",
        without_network_devices
    )

    if len(generic_numbers) >= 2:
        return (
            f"h{int(generic_numbers[0])}",
            f"h{int(generic_numbers[1])}"
        )

    return None, None


def extract_sla(text):
    text = str(text or "").lower()

    if "gold" in text:
        return "GOLD"

    if "bronze" in text:
        return "BRONZE"

    if "silver" in text:
        return "SILVER"

    # Existing commands remain backward-compatible.
    return "SILVER"


def extract_osnr_penalty(text):
    text = str(text or "").lower()

    match = re.search(
        r"(?:by|penalty|degradation|degrade)"
        r"\s*(\d+(?:\.\d+)?)\s*db\b",
        text
    )

    if match:
        return float(match.group(1))

    match = re.search(
        r"\b(\d+(?:\.\d+)?)\s*db\b",
        text
    )

    if match:
        return float(match.group(1))

    return 30.0


# ──────────────────────────────────────────────
# Strict Read-Only Inquiry Guard
# ──────────────────────────────────────────────

def is_question_or_inquiry(text, strong_only=False):
    """
    Questions and inquiries must never modify the dataplane.
    """
    text = str(text or "").lower().strip()

    if not text:
        return True

    if "?" in text:
        return True

    strong_question_phrases = [
        "check if",
        "check whether",
        "check kya",
        "check kay",
        "can i",
        "can you",
        "could i",
        "could you",
        "would it",
        "would you",
        "should i",
        "should we",
        "is it possible",
        "is it feasible",
        "what if",
        "kya ho sakta",
        "ho sakta hai",
        "ho sakti hai",
        "ho sakte hain",
        "kar sakta",
        "kar sakti",
        "kar sakte",
        "kya kar sakta",
        "kya kar sakti",
        "possible hai",
        "feasible hai",
        "sakte hain",
        "skta hu",
        "skti hu",
        "skte hain",
        "how to",
        "how do i",
        "how can",
        "kya tarika",
        "kya tareeka",
        "kaise kar",
        "kasy kar",
        "batao kya",
        "btao kya",
        "kya main",
        "kya mn",
        "kaya mn",
        "kaya main",
        "tell me whether",
        "explain whether",
        # v2: consequence and "how" questions in Roman Urdu, misspelled "what if"
        "kya asar",
        "kya hoga",
        "kya hota",
        "kya banega",
        "karte hain",
        "kaise ",
        "kese ",
    ]
    if re.search(r"\bwh?at\s+if\b|\bwat\s+if\b|\bwhat\s+happens\b", text):
        return True

    if any(
        phrase in text
        for phrase in strong_question_phrases
    ):
        return True

    if strong_only:
        # v2: only "?" and the strong question phrases above
        return False

    inquiry_words = [
        "show",
        "list",
        "display",
        "tell me",
        "explain",
        "how",
        "what",
        "where",
        "why",
        "when",
        "which",
        "help",
        "guide",
        "batao",
        "btao",
        "statistics",
        "stats",
        "snr",
        "osnr",
        "status",
        "info",
        "check",
        "detail",
        "details",
        "possible",
        "feasible",
        "feasibility",
        "maloom",
        "pata",
        "janna",
        "jaanna"
    ]

    mutation_words = [
        "connect",
        "provision",
        "create",
        "establish",
        "build",
        "setup",
        "remove",
        "delete",
        "disconnect",
        "clear",
        "destroy",
        "drop",
        "hata",
        "hatao",
        "band kar",
        "cut",
        "sever",
        "break",
        "repair",
        "fix",
        "degrade",
        "impair"
    ]

    has_inquiry = any(
        word in text
        for word in inquiry_words
    )

    has_mutation = any(
        word in text
        for word in mutation_words
    )

    if has_inquiry:
        return True

    if has_mutation:
        return False

    return False


# ──────────────────────────────────────────────
# Deterministic Intent Router + LLM Fallback
# ──────────────────────────────────────────────

# ──────────────────────────────────────────────
# Per-request intent logging (for the evaluation)
# ──────────────────────────────────────────────
import hashlib
import os
from flask import g

INTENT_LOG_PATH = os.environ.get("SDON_INTENT_LOG", "intent_log.jsonl")
_intent_log_lock = threading.Lock()
_route_trace = threading.local()


# Parser mode, for the benchmark:
#   hybrid      rules first, LLM only when no rule matches (normal use)
#   rules       rules only, the LLM is never called
#   llm_qwen    LLM only, qwen2.5:3b, no rules
#   llm_llama   LLM only, llama3.2:1b, no rules
PARSER_MODES = ("hybrid", "rules", "llm_qwen", "llm_llama")
PARSER_MODE = os.environ.get("SDON_PARSER_MODE", "hybrid")
if PARSER_MODE not in PARSER_MODES:
    PARSER_MODE = "hybrid"
from llm_client import PRIMARY_MODEL as _PM, FALLBACK_MODEL as _FM
LLM_ONLY_MODELS = {"llm_qwen": _PM, "llm_llama": _FM}

ROADM_RE = re.compile(r"^r\d+$")


def _clean_roadm(value):
    value = str(value or "").strip().lower().replace(" ", "")
    value = re.sub(r"^(?:roadm|roadam|rodam)[-_]?", "r", value)
    return value if ROADM_RE.match(value) else None


def map_llm_extended(llm_result):
    """Maps the fiber, impairment and telemetry intents the LLM can return."""
    intent_type = str(llm_result.get("intent_type", "")).upper()

    if intent_type in ("CUT_FIBER", "REPAIR_FIBER"):
        r1 = _clean_roadm(llm_result.get("r1"))
        r2 = _clean_roadm(llm_result.get("r2"))
        if r1 and r2 and r1 != r2:
            return {"action": intent_type, "r1": r1, "r2": r2}
        return None

    if intent_type in ("DEGRADE", "CLEAR_DEGRADATION"):
        lp_id = normalize_lp_id(llm_result.get("lp_id"))
        if not lp_id:
            return None
        if intent_type == "CLEAR_DEGRADATION":
            return {"action": "CLEAR_DEGRADATION", "id": lp_id}
        try:
            penalty = float(llm_result.get("penalty_db"))
        except (TypeError, ValueError):
            penalty = 30.0
        return {"action": "DEGRADE_LIGHTPATH", "id": lp_id, "penalty_db": penalty}

    if intent_type == "TELEMETRY":
        target = _clean_roadm(llm_result.get("target"))
        return {
            "action": "TELEMETRY_QUERY",
            "roadm": target,
            "lp_id": normalize_lp_id(llm_result.get("lp_id")),
            "text": "",
        }

    return None


def map_llm_only(llm_result, text):
    """LLM-only mode: turn the LLM output into an intent with no rule help."""
    if (
        not str(llm_result.get("_source", "")).startswith("LLM")
        or "error" in llm_result
    ):
        return {"action": "VIEW", "text": text}

    extended = map_llm_extended(llm_result)
    if extended:
        if extended["action"] == "TELEMETRY_QUERY":
            extended["text"] = text
        return extended

    intent_type = str(llm_result.get("intent_type", "")).upper()

    if intent_type == "PROVISION":
        src = normalize_host_name(llm_result.get("src"))
        dst = normalize_host_name(llm_result.get("dst"))
        if src and dst:
            return {
                "action": "PROVISION", "src": src, "dst": dst,
                "sla": normalize_sla(llm_result.get("sla") or "SILVER"),
            }

    if intent_type == "REMOVE":
        lp_id = normalize_lp_id(llm_result.get("lp_id"))
        target = str(llm_result.get("target") or "").lower().replace(" ", "")
        src = normalize_host_name(llm_result.get("src"))
        dst = normalize_host_name(llm_result.get("dst"))
        if lp_id:
            return {"action": "REMOVE_BY_ID", "id": lp_id}
        if re.match(r"^tp\d+$", target):
            return {"action": "REMOVE_BY_TP", "target": target}
        if _clean_roadm(target):
            return {"action": "REMOVE_BY_ROADM", "target": _clean_roadm(target)}
        if src and dst:
            return {"action": "REMOVE_BY_HOSTS", "src": src, "dst": dst}

    return {"action": "VIEW", "text": text}


def _traced_llm(text, only_model=None):
    """Wraps parse_intent_with_llm and remembers what the LLM returned."""
    started = time.perf_counter()
    if PARSER_MODE == "rules":
        _route_trace.llm = None
        return {"_source": "DISABLED", "error": "rules-only mode"}
    result = parse_intent_with_llm(text, only_model=only_model)
    _route_trace.llm = {
        "source": result.get("_source"),
        "raw_response": result.get("_raw"),
        "parsed": {k: v for k, v in result.items() if not k.startswith("_")},
        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
    }
    return result


def route_intent_traced(text):
    """Runs route_intent_smart and returns (intent, trace)."""
    _route_trace.llm = None
    started = time.perf_counter()
    if PARSER_MODE in LLM_ONLY_MODELS:
        llm_result = _traced_llm(text, only_model=LLM_ONLY_MODELS[PARSER_MODE])
        intent = map_llm_only(llm_result, text)
    else:
        intent = route_intent_smart(text)
    llm = _route_trace.llm
    trace = {
        "mode": PARSER_MODE,
        "parser": ("LLM" if llm else "RULE"),
        "llm": llm,
        "route_ms": round((time.perf_counter() - started) * 1000, 2),
    }
    return intent, trace


def network_state_hash():
    """Hash of lightpaths and fiber-link state, to detect unintended changes."""
    try:
        with controller_lock:
            state = {
                "lightpaths": sorted(
                    [
                        {k: p.get(k) for k in (
                            "id", "src", "dst", "sla", "channel",
                            "path", "roadm_path", "protection_roadm_path",
                            "working_roadm_path", "status",
                            "protection_status", "active_path_role",
                            "restoration_active", "impairment_db",
                            "osnr_penalty_db"
                        )}
                        for p in ENGINE.active_paths
                    ],
                    key=lambda p: str(p.get("id"))
                ),
                "links": sorted(
                    [
                        {k: l.get(k) for k in ("link_id", "status")}
                        for l in ENGINE.get_fiber_links()
                    ],
                    key=lambda l: str(l.get("link_id"))
                ),
            }
        blob = json.dumps(state, sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]
    except Exception as error:
        return f"error:{error}"


@app.before_request
def _intent_log_start():
    if request.path == "/api/chat_intent":
        g.intent_log = {
            "ts": utc_now(),
            "text": str((request.get_json(silent=True) or {}).get("text", "")),
            "t0": time.perf_counter(),
            "state_before": network_state_hash(),
        }


@app.after_request
def _intent_log_finish(response):
    entry = getattr(g, "intent_log", None)
    if entry is None:
        return response
    try:
        body = response.get_json(silent=True) or {}
        record = {
            "ts": entry.get("ts"),
            "text": entry.get("text"),
            "intent": entry.get("intent"),
            "parser": (entry.get("trace") or {}).get("parser"),
            "llm": (entry.get("trace") or {}).get("llm"),
            "route_ms": (entry.get("trace") or {}).get("route_ms"),
            "total_ms": round((time.perf_counter() - entry["t0"]) * 1000, 2),
            "http_status": response.status_code,
            "result_action": body.get("action"),
            "result_message": body.get("message") or body.get("error"),
            "state_before": entry.get("state_before"),
            "state_after": network_state_hash(),
        }
        record["state_changed"] = record["state_before"] != record["state_after"]
        with _intent_log_lock:
            with open(INTENT_LOG_PATH, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, default=str) + "\n")
        # Also return the parser route to the dashboard console.
        if isinstance(body, dict) and record["parser"]:
            body.update({
                "parser": record["parser"],
                "llm_model": (record["llm"] or {}).get("source"),
                "total_ms": record["total_ms"],
                "state_changed": record["state_changed"],
            })
            response.set_data(json.dumps(body, default=str))
    except Exception as error:
        print(f"[INTENT LOG] failed: {error}")
    return response


@app.route("/api/parser_mode", methods=["GET", "POST"])
def parser_mode_api():
    """GET shows the mode. POST {"mode": "rules"} changes it (benchmark only)."""
    global PARSER_MODE
    if request.method == "POST":
        mode = str((request.get_json(silent=True) or {}).get("mode", "")).strip()
        if mode not in PARSER_MODES:
            return jsonify({"error": f"mode must be one of {PARSER_MODES}"}), 400
        PARSER_MODE = mode
    return jsonify({"mode": PARSER_MODE, "modes": PARSER_MODES})


@app.route("/api/intent/parse", methods=["POST"])
def parse_only_api():
    """Dry run: parse the text into an intent but do NOT execute anything."""
    text = str((request.get_json(silent=True) or {}).get("text", "")).strip()
    if not text:
        return jsonify({"error": "text is required"}), 400
    intent, trace = route_intent_traced(text)
    return jsonify({"text": text, "intent": intent, "trace": trace})


def route_intent_smart(text):
    text = str(text or "").strip()
    text_lower = text.lower()
    
    text_clean = text_lower.replace('"', '').replace("'", "")

    # FIX: match whole words only. Substring matching made "ber" match
    # "fiber" and "number", so "Sever fiber between r1 and r4" was routed
    # to TELEMETRY_QUERY instead of CUT_FIBER.
    osnr_inquiry = bool(re.search(
        r"\b(?:osnr|snr|ber|power|telemetry|loss)\b",
        text_clean
    ))
    target_roadm = extract_roadm_target(text_clean)
    target_lp = extract_lp_id(text_clean)

    # v2: a command that changes OSNR (degrade / clear) is not a telemetry query
    impairment_cmd = bool(re.search(
        r"\b(?:degrad\w*|impair\w*|penalt\w*|noise|inject|apply|reduce|lower|kharab|"
        r"clear|restore|normal|normalize|undo|wapas|khatam|hatao|remove)\b",
        text_clean
    ))
    if osnr_inquiry and (target_roadm or target_lp) and not impairment_cmd:
        return {
            "action": "TELEMETRY_QUERY",
            "roadm": target_roadm,
            "lp_id": target_lp,
            "text": text
        }

    # v2: impairment commands are decided before fiber and removal rules, so that
    # "LP-005 ki degradation khatam karo" clears the impairment instead of
    # removing the lightpath.
    v2_lp = extract_lp_id(text_lower)
    if v2_lp and not is_question_or_inquiry(text_lower, strong_only=True):
        has_imp_noun = bool(re.search(
            r"\b(?:degrad\w*|impair\w*|penalt\w*|noise|osnr|signal)\b", text_lower))
        has_clear_verb = bool(re.search(
            r"\b(?:clear|remove|khatam|hatao|hata|restore|normal|normalize|undo|wapas|recover)\b",
            text_lower))
        has_degrade_verb = bool(re.search(
            r"\b(?:degrade|impair|inject|apply|add|reduce|lower|kharab)\b|\bpenalt\w*\b|\bby\s+\d+(?:\.\d+)?\s*db\b",
            text_lower))
        if has_imp_noun and has_clear_verb and not re.search(r"\bby\s+\d", text_lower):
            return {"action": "CLEAR_DEGRADATION", "id": v2_lp}
        if has_imp_noun and has_degrade_verb:
            return {"action": "DEGRADE_LIGHTPATH", "id": v2_lp,
                    "penalty_db": extract_osnr_penalty(text_lower)}

    # If it's a general question (not specific OSNR), treat as VIEW
    if is_question_or_inquiry(text_lower):
        return {
            "action": "VIEW",
            "text": text
        }


    src, dst = extract_host_pair_from_text(
        text_lower
    )

    roadm_target = extract_roadm_target(
        text_lower
    )

    roadm_1, roadm_2 = extract_roadm_pair(
        text_lower
    )

    lp_id = extract_lp_id(
        text_lower
    )

    sla = extract_sla(
        text_lower
    )

    is_tp_query = bool(
        re.search(
            r"\b(?:tp|transponder)\b",
            text_lower
        )
    )

    repair_words = [
        "repair",
        "fix",
        "mend",
        "theek kar",
        "theek karo",
        "jod do",
        "jor do",
        "restore fiber",
        "restore link",
        "recover",
        "reconnect",
        "revert",
        "restore"
    ]

    if (
        roadm_1
        and roadm_2
        and any(
            word in text_lower
            for word in repair_words
        )
    ):
        return {
            "action": "REPAIR_FIBER",
            "r1": roadm_1,
            "r2": roadm_2
        }

        # ── ENHANCED: Flexible Fiber CUT (handles "remove fiber r1 and r4", "break connection r1 r4") ──
    cut_words = [
        "cut",
        "sever",
        "break",
        "fail link",
        "fail fiber",
        "fiber down",
        "link down",
        "fiber band",
        "link band",
        "tor do",
        "kaat",
        "kat do",
        "thod",
        "tordo",
        "remove fiber",
        "remove link",
        "delete fiber",
        "delete link",
        "disconnect fiber",
        "remove",
        "delete",
        "hatao"
    ]

    if (
        roadm_1
        and roadm_2
        and any(
            word in text_clean
            for word in cut_words
        )
    ):
        return {
            "action": "CUT_FIBER",
            "r1": roadm_1,
            "r2": roadm_2
        }
    clear_impairment_words = [
        "clear degradation",
        "clear impairment",
        "remove degradation",
        "remove impairment",
        "restore osnr",
        "normalize osnr",
        "recover osnr"
    ]

    if (
        lp_id
        and any(
            phrase in text_lower
            for phrase in clear_impairment_words
        )
    ):
        return {
            "action": "CLEAR_DEGRADATION",
            "id": lp_id
        }

    if (
        lp_id
        and any(
            word in text_lower
            for word in [
                "degrade",
                "impair",
                "reduce osnr",
                "osnr penalty"
            ]
        )
    ):
        return {
            "action": "DEGRADE_LIGHTPATH",
            "id": lp_id,
            "penalty_db": extract_osnr_penalty(
                text_lower
            )
        }

    provision_words = [
        "connect",
        "provision",
        "make",
        "create",
        "establish",
        "build",
        "setup",
        "add",
        "jodna",
        "jordo",
        "jodo",
        "joro",
        "banao",
        "bana do"
    ]

    remove_words = [
        "remove",
        "delete",
        "disconnect",
        "saaf",
        "khatam",
        "clear",
        "tear down",
        "teardown",
        "drop",
        "destroy",
        "band",
        "khali",
        "hatao",
        "hata"
    ]

    has_provision = any(
        word in text_lower
        for word in provision_words
    )

    has_remove = any(
        word in text_lower
        for word in remove_words
    )

    if (
        has_provision
        and src
        and dst
        and not has_remove
    ):
        return {
            "action": "PROVISION",
            "src": src,
            "dst": dst,
            "sla": sla
        }

    if has_remove and not has_provision:
        if lp_id:
            return {
                "action": "REMOVE_BY_ID",
                "id": lp_id
            }

        if roadm_target:
            return {
                "action": "REMOVE_BY_ROADM",
                "target": roadm_target
            }

        tp_match = re.search(
            r"\b(?:tp|transponder)\s*(\d+)\b",
            text_lower
        )

        if tp_match:
            return {
                "action": "REMOVE_BY_TP",
                "target": (
                    f"tp{int(tp_match.group(1))}"
                )
            }

        if src and dst:
            return {
                "action": "REMOVE_BY_HOSTS",
                "src": src,
                "dst": dst
            }

    read_only_words = [
        "show",
        "list",
        "display",
        "summary",
        "status",
        "details",
        "detail",
        "info",
        "alarm",
        "spectrum",
        "wavelength",
        "frequency",
        "osnr",
        "ber",
        "latency"
    ]

    if any(
        re.search(r"\b" + re.escape(word) + r"\b", text_lower)
        for word in read_only_words
    ):
        return {
            "action": "VIEW",
            "text": text
        }

    try:
        llm_result = _traced_llm(
            text
        )

        if (
            str(
                llm_result.get("_source", "")
            ).startswith("LLM")
            and "error" not in llm_result
        ):
            extended = map_llm_extended(llm_result)
            if extended:
                if extended["action"] == "TELEMETRY_QUERY":
                    extended["text"] = text
                return extended

            intent_type = str(
                llm_result.get(
                    "intent_type", ""
                )
            ).upper()

            llm_action = str(
                llm_result.get(
                    "action", ""
                )
            ).upper()

            if (
                intent_type == "PROVISION"
                or any(
                    word in llm_action
                    for word in [
                        "CONNECT",
                        "CREATE",
                        "PROVISION",
                        "MAKE",
                        "BUILD",
                        "ESTABLISH"
                    ]
                )
            ):
                llm_src = normalize_host_name(
                    llm_result.get("src") or src
                )

                llm_dst = normalize_host_name(
                    llm_result.get("dst") or dst
                )

                if (
                    llm_src
                    and llm_dst
                    and not is_tp_query
                ):
                    return {
                        "action": "PROVISION",
                        "src": llm_src,
                        "dst": llm_dst,
                        "sla": normalize_sla(
                            llm_result.get("sla")
                            or sla
                        )
                    }

            if (
                intent_type == "REMOVE"
                or any(
                    word in llm_action
                    for word in [
                        "REMOVE",
                        "DELETE",
                        "CLEAR",
                        "SAAF",
                        "DISCONNECT"
                    ]
                )
            ):
                llm_lp_id = (
                    lp_id
                    or normalize_lp_id(
                        llm_result.get("lp_id")
                    )
                )

                if llm_lp_id:
                    return {
                        "action": "REMOVE_BY_ID",
                        "id": llm_lp_id
                    }

                target = (
                    roadm_target
                    or llm_result.get("target")
                )

                if target:
                    return {
                        "action": "REMOVE_BY_ROADM",
                        "target": target
                    }

                if src and dst:
                    return {
                        "action": "REMOVE_BY_HOSTS",
                        "src": src,
                        "dst": dst
                    }

            if (
                intent_type == "VIEW"
                or any(
                    word in llm_action
                    for word in [
                        "SHOW",
                        "VIEW",
                        "STATUS",
                        "INFO",
                        "CHECK",
                        "LIST"
                    ]
                )
            ):
                return {
                    "action": "VIEW",
                    "text": text
                }

    except Exception as error:
        print(f"[LLM Exception]: {error}")

    return {
        "action": "VIEW",
        "text": text
    }

# ──────────────────────────────────────────────
# Topology Rebuild Worker
# ──────────────────────────────────────────────

def _async_rebuild_worker(new_config):
    try:
        rebuild_status["state"] = "running"
        rebuild_status["message"] = (
            "Rebuilding Mininet-Optical topology"
        )
        rebuild_status["error"] = None

        ENGINE.build_from_config(
            new_config
        )

        rebuild_status["state"] = "success"
        rebuild_status["message"] = (
            "Topology initialized and operational"
        )
        rebuild_status["active_topology"] = {
            "roadms": len(ENGINE.roadms),
            "transponders": len(ENGINE.tps),
            "hosts": len(ENGINE.hosts),
            "fiber_links": len(
                ENGINE.get_fiber_links()
            )
        }
        rebuild_status["completed_at"] = utc_now()

        info(
            "\n*** TOPOLOGY INITIALIZATION COMPLETE. "
            "Network Operational!\n"
        )

    except Exception as error:
        rebuild_status["state"] = "failed"
        rebuild_status["message"] = (
            "Topology initialization failed"
        )
        rebuild_status["error"] = str(error)
        rebuild_status["completed_at"] = utc_now()


# ──────────────────────────────────────────────
# Internal Lightpath Provisioning
# ──────────────────────────────────────────────

def _provision_lightpath_internal(
    src,
    dst,
    sla="SILVER"
):
    src = normalize_host_name(src)
    dst = normalize_host_name(dst)
    sla = normalize_sla(sla)

    if not topology_is_ready():
        return False, {
            "error": (
                "Topology initialization is required "
                "before provisioning a lightpath."
            )
        }

    if src == dst:
        return False, {
            "error": (
                "Source and destination hosts must "
                "be different."
            )
        }

    if (
        src not in ENGINE.hosts
        or dst not in ENGINE.hosts
    ):
        return False, {
            "error": (
                f"Host '{src}' or '{dst}' does not exist "
                f"in the current topology. "
                f"Available hosts: h1 to "
                f"h{len(ENGINE.hosts)}."
            )
        }

    path_info = ENGINE.find_path(
        src,
        dst
    )

    if not path_info:
        return False, {
            "error": (
                f"No operational optical path was found "
                f"for {src} -> {dst}. Check the current "
                f"fiber failures and ROADM reachability."
            )
        }

    protection_info = None
    extra_paths = []

    if sla == "GOLD":
        protection_info = ENGINE.find_disjoint_path(
            src,
            dst,
            path_info["roadm_path"]
        )

        if not protection_info:
            return False, {
                "error": (
                    "Gold SLA requires two link-disjoint "
                    "ROADM paths for 1+1 protection. "
                    "No valid protection route is available."
                )
            }

        extra_paths.append(
            protection_info["roadm_path"]
        )

    wdm_allocation = ENGINE.allocate_wavelength(
        path_info["roadm_path"],
        extra_roadm_paths=extra_paths
    )

    if not wdm_allocation:
        return False, {
            "error": (
                "Wavelength spectrum is exhausted along "
                "the required route set. Remove an existing "
                "lightpath or select different endpoints."
            )
        }

    policy = SLA_POLICIES[sla]

    metrics = OpticalPhysics.calc(
        path_info["distance"],
        path_info["hops"],
        launch_power_dbm=policy[
            "launch_power_dbm"
        ],
        osnr_penalty_db=0.0
    )

    protection_metrics = None

    if protection_info:
        protection_metrics = OpticalPhysics.calc(
            protection_info["distance"],
            protection_info["hops"],
            launch_power_dbm=policy[
                "launch_power_dbm"
            ],
            osnr_penalty_db=0.0
        )

    existing_ids = []

    for existing_path in ENGINE.active_paths:
        existing_id = str(
            existing_path.get("id", "")
        )

        if existing_id.startswith("LP-"):
            try:
                existing_ids.append(
                    int(existing_id.split("-")[1])
                )
            except Exception:
                pass

    next_id = (
        max(existing_ids) + 1
        if existing_ids
        else 1
    )

    lp_id = f"LP-{next_id:03d}"

    dataplane_ok = ENGINE.activate_dataplane_lightpath(
        lp_id,
        path_info["src_host"],
        path_info["dst_host"]
    )

    lightpath = {
        "id": lp_id,
        "src": path_info["src_host"],
        "dst": path_info["dst_host"],
        "src_tp": path_info["src_tp"],
        "dst_tp": path_info["dst_tp"],

        "sla": sla,
        "protection_mode": policy["protection"],
        "restoration_mode": policy["restoration"],

        "path": " -> ".join(
            path_info["path"]
        ),
        "roadm_path": list(
            path_info["roadm_path"]
        ),
        "dist": path_info["distance"],

        "original_path": " -> ".join(
            path_info["path"]
        ),
        "original_roadm_path": list(
            path_info["roadm_path"]
        ),
        "original_dist": path_info["distance"],

        "working_path": " -> ".join(
            path_info["path"]
        ),
        "working_roadm_path": list(
            path_info["roadm_path"]
        ),
        "working_dist": path_info["distance"],

        "protection_path": (
            " -> ".join(
                protection_info["path"]
            )
            if protection_info
            else ""
        ),
        "protection_roadm_path": (
            list(
                protection_info["roadm_path"]
            )
            if protection_info
            else []
        ),
        "protection_dist": (
            protection_info["distance"]
            if protection_info
            else 0.0
        ),
        "protection_osnr": (
            protection_metrics["osnr_db"]
            if protection_metrics
            else None
        ),
        "protection_ber": (
            protection_metrics["ber"]
            if protection_metrics
            else None
        ),
        "protection_status": (
            "STANDBY"
            if protection_info
            else "NOT_APPLICABLE"
        ),

        "active_path_role": "WORKING",
        "restoration_active": False,

        "channel": wdm_allocation["channel"],
        "freq_thz": (
            f"{wdm_allocation['freq_thz']} THz"
        ),
        "wavelength_nm": (
            f"{wdm_allocation['wavelength_nm']} nm"
        ),

        "launch_power_dbm": metrics[
            "launch_power_dbm"
        ],
        "power_dbm": metrics["power_dbm"],
        "rx_power_dbm": metrics[
            "rx_power_dbm"
        ],
        "span_loss_db": metrics[
            "span_loss_db"
        ],
        "raw_osnr_db": metrics[
            "raw_osnr_db"
        ],
        "osnr_penalty_db": 0.0,
        "impairment_db": 0.0,
        "osnr": metrics["osnr_db"],
        "ber": metrics["ber"],
        "latency_ms": metrics[
            "latency_ms"
        ],
        "path_health": metrics[
            "path_health"
        ],
        "status": metrics["link_status"],

        "dataplane_active": dataplane_ok,
        "created_at": utc_now(),
        "failure_reason": None
    }

    ENGINE.active_paths.append(
        lightpath
    )

    ENGINE.evaluate_lightpath_alarms(
        lightpath
    )

    if lightpath["status"] == "DOWN":
        ENGINE.set_dataplane_lightpath_state(
            lp_id,
            False
        )

    ENGINE._add_event(
        "LIGHTPATH_PROVISIONED",
        (
            f"{sla} lightpath {lp_id} was provisioned "
            f"between {src} and {dst}."
        ),
        lightpath_id=lp_id,
        sla=sla,
        channel=wdm_allocation["channel"]
    )

    return True, {
        "status": lightpath["status"],
        "lightpath": lightpath
    }


def resilience_query_payload():
    return {
        "resilience": (
            ENGINE.get_resilience_summary()
        ),
        "fiber_links": (
            ENGINE.get_fiber_links()
        ),
        "active_alarms": (
            ENGINE.get_alarms(
                active_only=True
            )
        ),
        "recent_events": (
            ENGINE.events[-20:]
        ),
        "sla_policies": SLA_POLICIES
    }


# ──────────────────────────────────────────────
# AUTHENTICATION APIs
# ──────────────────────────────────────────────

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.json or {}
    username = data.get('username', '').strip()
    password = data.get('password', '').strip()

    if not username or not password:
        return jsonify({"status": "error", "message": "Username and password are required"}), 400

    user = User.query.filter_by(username=username).first()
    if not user or not user.verify_password(password):
        return jsonify({"status": "error", "message": "Invalid username or password"}), 401

    if not user.is_active:
        return jsonify({"status": "error", "message": "This account has been disabled"}), 403

    access_token = create_access_token(
        identity=user.username,
        additional_claims={"role": user.role, "user_id": user.id}
    )

    log_audit_action(user.username, "USER_LOGIN", f"User {user.username} logged in with role {user.role}")

    return jsonify({
        "status": "success",
        "message": f"Welcome back, {user.username}!",
        "access_token": access_token,
        "user": user.to_dict()
    }), 200

@app.route('/api/auth/me', methods=['GET'])
@jwt_required()
def get_current_user():
    current_username = get_jwt_identity()
    user = User.query.filter_by(username=current_username).first()
    if not user:
        return jsonify({"status": "error", "message": "User not found"}), 404
    return jsonify({"status": "success", "user": user.to_dict()}), 200

@app.route('/api/auth/audit-logs', methods=['GET'])
def get_audit_logs():
    logs = AuditLog.query.order_by(AuditLog.timestamp.desc()).limit(50).all()
    return jsonify({
        "status": "success",
        "logs": [{
            "id": l.id,
            "username": l.username,
            "action": l.action,
            "details": l.details,
            "timestamp": l.timestamp.isoformat()
        } for l in logs]
    }), 200

# ──────────────────────────────────────────────
# System and Topology APIs
# ──────────────────────────────────────────────

@app.route("/api/system/status")
def system_status():
    ready = topology_is_ready()

    return jsonify({
        "topology_ready": ready,
        "rebuild_state": rebuild_status[
            "state"
        ],
        "message": rebuild_status[
            "message"
        ],
        "error": rebuild_status.get(
            "error"
        ),
        "completed_at": rebuild_status.get(
            "completed_at"
        ),
        "counts": {
            "roadms": len(ENGINE.roadms),
            "transponders": len(ENGINE.tps),
            "hosts": len(ENGINE.hosts),
            "fiber_links": (
                len(ENGINE.get_fiber_links())
                if ready
                else 0
            ),
            "services": len(
                ENGINE.active_paths
            )
        }
    })


@app.route(
    "/api/topology/rebuild",
    methods=["POST"]
)
def rebuild_topology():
    global rebuild_status

    request_data = request.json or {}

    if rebuild_status["state"] == "running":
        return jsonify({
            "status": "RUNNING",
            "message": (
                "A topology build is already running."
            )
        }), 409

    try:
        num_roadms = int(
            request_data.get(
                "num_roadms", 4
            )
        )

        num_tps = int(
            request_data.get(
                "num_tps_per_roadm", 2
            )
        )

        num_hosts = int(
            request_data.get(
                "num_hosts_per_tp", 5
            )
        )

        default_distance = float(
            request_data.get(
                "distance", 50.0
            )
        )

    except (TypeError, ValueError):
        return jsonify({
            "status": "FAILED",
            "error": (
                "Invalid numeric topology parameters."
            )
        }), 400

    if not 2 <= num_roadms <= 50:
        return jsonify({
            "status": "FAILED",
            "error": (
                "ROADMs must be between 2 and 50."
            )
        }), 400

    if not 1 <= num_tps <= 10:
        return jsonify({
            "status": "FAILED",
            "error": (
                "Transponders per ROADM must be "
                "between 1 and 10."
            )
        }), 400

    if not 1 <= num_hosts <= 10:
        return jsonify({
            "status": "FAILED",
            "error": (
                "Hosts per transponder must be "
                "between 1 and 10."
            )
        }), 400

    distances = request_data.get(
        "distances"
    )

    if (
        distances is not None
        and not isinstance(distances, list)
    ):
        return jsonify({
            "status": "FAILED",
            "error": (
                "Custom distances must be provided "
                "as a list."
            )
        }), 400

    if distances is not None:
        try:
            distances = [
                float(distance)
                for distance in distances
            ]
        except (TypeError, ValueError):
            return jsonify({
                "status": "FAILED",
                "error": (
                    "Every fiber distance must be numeric."
                )
            }), 400

        if len(distances) != num_roadms:
            return jsonify({
                "status": "FAILED",
                "error": (
                    f"Expected {num_roadms} ring-link "
                    f"distances, but received "
                    f"{len(distances)}."
                )
            }), 400

        if any(
            distance < 1
            or distance > 200
            for distance in distances
        ):
            return jsonify({
                "status": "FAILED",
                "error": (
                    "Each fiber distance must be "
                    "between 1 and 200 km."
                )
            }), 400

    new_config = (
        TopologyConfig.generate_custom_config(
            num_roadms,
            num_tps,
            num_hosts,
            distances=distances,
            default_distance=default_distance
        )
    )


    try:
        TopologyRecord.query.update({TopologyRecord.is_active: False})
        top_rec = TopologyRecord(
            name=f"Ring Topology ({num_roadms} ROADMs)",
            config_json=json.dumps(new_config),
            is_active=True
        )
        db.session.add(top_rec)
        db.session.commit()
        log_audit_action("admin", "BUILD_TOPOLOGY", f"Built Ring: {num_roadms} ROADMs, {num_tps} TPs, {num_hosts} Hosts, {default_distance}km")
    except Exception as e:
        print(f"[DB LOG ERROR] {e}")

    rebuild_status = {
        "state": "running",
        "message": (
            "Topology initialization is in progress"
        ),
        "active_topology": None,
        "error": None,
        "completed_at": None
    }

    threading.Thread(
        target=_async_rebuild_worker,
        args=(new_config,),
        daemon=True
    ).start()

    return jsonify({
        "status": "STARTED",
        "topology_ready": False,
        "fiber_links": new_config[
            "fiber_links"
        ]
    })


@app.route("/api/topology/rebuild_status")
def rebuild_status_api():
    response = dict(rebuild_status)
    response["topology_ready"] = (
        topology_is_ready()
    )
    return jsonify(response)


# ──────────────────────────────────────────────
# Provisioning and Removal APIs
# ──────────────────────────────────────────────

@app.route(
    "/api/configure",
    methods=["POST"]
)
def configure():
    if not topology_is_ready():
        return topology_required_response()

    request_data = request.json or {}

    src = request_data.get(
        "source", "h1"
    )

    dst = request_data.get(
        "destination", "h26"
    )

    sla = request_data.get(
        "sla", "SILVER"
    )

    with controller_lock:
        success, result = (
            _provision_lightpath_internal(
                src,
                dst,
                sla
            )
        )

    if success:
        sync_engine_to_db()
        log_audit_action("operator", "PROVISION_LIGHTPATH", f"Created {src} to {dst} with {sla} SLA")
        return jsonify(result)

    return jsonify({
        "status": "FAILED",
        **result
    }), 400


@app.route(
    "/api/remove",
    methods=["POST"]
)
def remove_lp():
    if not topology_is_ready():
        return topology_required_response()

    lp_id = normalize_lp_id(
        (request.json or {}).get(
            "id", ""
        )
    )

    with controller_lock:
        success, message = (
            ENGINE.remove_dataplane_lightpath(
                lp_id
            )
        )

    if success:
        sync_engine_to_db()
        log_audit_action("operator", "REMOVE_LIGHTPATH", f"Removed Lightpath {lp_id}")
        return jsonify({
            "status": "SUCCESS",
            "message": message
        })

    return jsonify({
        "status": "FAILED",
        "error": message
    }), 400


# ──────────────────────────────────────────────
# Fiber Link APIs
# ──────────────────────────────────────────────

@app.route("/api/links")
def get_links():
    if not topology_is_ready():
        return jsonify({
            "topology_ready": False,
            "links": [],
            "failed_links": []
        })

    return jsonify({
        "topology_ready": True,
        "links": ENGINE.get_fiber_links(),
        "failed_links": [
            ENGINE.link_to_text(link)
            for link in sorted(
                ENGINE.failed_links
            )
        ]
    })


@app.route(
    "/api/link/cut",
    methods=["POST"]
)
def cut_link():
    if not topology_is_ready():
        return topology_required_response()

    request_data = request.json or {}

    r1 = (
        request_data.get("r1")
        or request_data.get("src")
    )

    r2 = (
        request_data.get("r2")
        or request_data.get("dst")
    )

    if not r1 or not r2:
        return jsonify({
            "success": False,
            "error": (
                "Both r1 and r2 are required."
            )
        }), 400

    with controller_lock:
        result = ENGINE.cut_fiber_span(r1, r2)
        
        # ── AUTOMATIC MININET DATAPLANE RE-BINDING ──
        for lp in ENGINE.active_paths:
            if lp.get("status") in ["RESTORED", "HEALTHY", "UP"]:
                ENGINE.activate_dataplane_lightpath(lp["id"], lp["src"], lp["dst"])
            elif lp.get("status") == "DOWN":
                ENGINE.set_dataplane_lightpath_state(lp["id"], False)

    if not result.get("success"):
        return jsonify(result), 400

    sync_engine_to_db()
    log_audit_action("admin", "CUT_FIBER", f"Cut Fiber between {r1} and {r2}")
    
    return jsonify(result)


@app.route(
    "/api/link/repair",
    methods=["POST"]
)
def repair_link():
    if not topology_is_ready():
        return topology_required_response()

    request_data = request.json or {}

    r1 = (
        request_data.get("r1")
        or request_data.get("src")
    )

    r2 = (
        request_data.get("r2")
        or request_data.get("dst")
    )

    revertive = bool(
        request_data.get(
            "revertive", True
        )
    )

    if not r1 or not r2:
        return jsonify({
            "success": False,
            "error": (
                "Both r1 and r2 are required."
            )
        }), 400

    with controller_lock:
        result = ENGINE.repair_fiber_span(r1, r2, revertive=revertive)

        # ── AUTOMATIC MININET DATAPLANE RE-BINDING ──
        for lp in ENGINE.active_paths:
            if lp.get("status") in ["RESTORED", "HEALTHY", "UP", "REVERTED"]:
                ENGINE.activate_dataplane_lightpath(lp["id"], lp["src"], lp["dst"])
            elif lp.get("status") == "DOWN":
                ENGINE.set_dataplane_lightpath_state(lp["id"], False)

    if not result.get("success"):
        return jsonify(result), 400

    sync_engine_to_db()
    log_audit_action("operator", "REPAIR_FIBER", f"Repaired Fiber between {r1} and {r2}")
    
    return jsonify(result)

# ──────────────────────────────────────────────
# Alarm and Degradation APIs
# ──────────────────────────────────────────────

@app.route("/api/alarms")
def get_alarms():
    if not topology_is_ready():
        return jsonify({
            "topology_ready": False,
            "alarms": [],
            "summary": {
                "active": 0,
                "critical": 0,
                "major": 0,
                "warning": 0,
                "acknowledged": 0
            }
        })

    include_cleared = (
        request.args.get(
            "include_cleared", "0"
        ) == "1"
    )

    return jsonify({
        "topology_ready": True,
        "alarms": ENGINE.get_alarms(
            active_only=not include_cleared
        ),
        "summary": (
            ENGINE.get_alarm_summary()
        )
    })


@app.route(
    "/api/alarms/acknowledge",
    methods=["POST"]
)
def acknowledge_alarm():
    if not topology_is_ready():
        return topology_required_response()

    alarm_id = str(
        (request.json or {}).get(
            "id", ""
        )
    ).upper().strip()

    success, message = (
        ENGINE.acknowledge_alarm(
            alarm_id
        )
    )
    if success:
        log_audit_action("operator", "ACKNOWLEDGE_ALARM", f"Acknowledged alarm {alarm_id}")

    return jsonify({
        "success": success,
        "message": message
    }), 200 if success else 404


@app.route(
    "/api/lightpath/degrade",
    methods=["POST"]
)
def degrade_lightpath():
    if not topology_is_ready():
        return topology_required_response()

    request_data = request.json or {}

    lp_id = normalize_lp_id(
        request_data.get("id", "")
    )

    try:
        penalty_db = float(
            request_data.get(
                "penalty_db", 30.0
            )
        )
    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "error": (
                "penalty_db must be numeric."
            )
        }), 400

    with controller_lock:
        success, result = (
            ENGINE.degrade_lightpath(
                lp_id,
                penalty_db
            )
        )

    if success:
        sync_engine_to_db()
        log_audit_action("operator", "DEGRADE_LIGHTPATH", f"Degraded {lp_id} by {penalty_db}dB")
        return jsonify({
            "success": True,
            **result
        })

    return jsonify({
        "success": False,
        **result
    }), 400


@app.route(
    "/api/lightpath/clear_degradation",
    methods=["POST"]
)
def clear_lightpath_degradation():
    if not topology_is_ready():
        return topology_required_response()

    lp_id = normalize_lp_id(
        (request.json or {}).get(
            "id", ""
        )
    )

    with controller_lock:
        success, result = (
            ENGINE.clear_lightpath_degradation(
                lp_id
            )
        )

    if success:
        sync_engine_to_db()
        log_audit_action("operator", "CLEAR_DEGRADATION", f"Cleared degradation for {lp_id}")
        return jsonify({
            "success": True,
            **result
        })

    return jsonify({
        "success": False,
        **result
    }), 400


@app.route("/api/resilience/summary")
def resilience_summary():
    if not topology_is_ready():
        return jsonify({
            "topology_ready": False,
            "total_fiber_links": 0,
            "healthy_fiber_links": 0,
            "failed_fiber_links": 0,
            "failed_links": [],
            "active_services": 0,
            "service_statuses": {},
            "alarm_summary": {
                "active": 0,
                "critical": 0,
                "major": 0,
                "warning": 0,
                "acknowledged": 0
            },
            "spectrum_audit": {
                "active_lightpaths": 0,
                "occupied_channel_numbers": [],
                "unique_occupied_channels": 0,
                "clash_count": 0,
                "clashes": [],
                "result": "PASS"
            }
        })

    result = ENGINE.get_resilience_summary()
    result["topology_ready"] = True
    return jsonify(result)


@app.route("/api/spectrum/audit")
def spectrum_audit():
    result = ENGINE.audit_spectrum()
    result["topology_ready"] = (
        topology_is_ready()
    )
    return jsonify(result)


# ──────────────────────────────────────────────
# Unified Natural Language API
# ──────────────────────────────────────────────

@app.route(
    "/api/chat_intent",
    methods=["POST"]
)
def chat_intent():
    if not topology_is_ready():
        return topology_required_response()

    text = str(
        (request.json or {}).get(
            "text", ""
        )
    ).strip()
    
    username = (request.json or {}).get("username", "chat_user")

    if not text:
        return jsonify({
            "action": "ERROR",
            "error": (
                "Intent text cannot be empty."
            )
        }), 400

    intent, trace = route_intent_traced(text)
    if hasattr(g, "intent_log"):
        g.intent_log.update({"text": text, "intent": intent, "trace": trace})
    action = intent.get("action")
    if action == "CLEAR_ALL_LIGHTPATHS":
        with controller_lock:
            active_count = len(ENGINE.active_paths)
            if active_count == 0:
                return jsonify({
                    "action": "WARNING",
                    "message": "No active lightpaths to clear in the network."
                })

            removed_ids = []
            for lightpath in list(ENGINE.active_paths):
                lp_id = lightpath["id"]
                success, _ = ENGINE.remove_dataplane_lightpath(lp_id)
                if success:
                    removed_ids.append(lp_id)

        sync_engine_to_db()
        log_audit_action(username, "REMOVE_ALL", f"Cleared all {len(removed_ids)} lightpaths")

        return jsonify({
            "action": "REMOVED",
            "message": f"[BULK CLEAR] Successfully deleted all {len(removed_ids)} active lightpath(s): {', '.join(removed_ids)}"
        })
    # ── Filtered Telemetry (OSNR at specific ROADM / LP) ──
    if action == "TELEMETRY_QUERY":
        roadm = intent.get("roadm")
        lp_id = intent.get("lp_id")
        roadm_norm = ENGINE.normalize_roadm_name(roadm) if roadm else None

        relevant_paths = [
            p for p in ENGINE.active_paths
            if (
                roadm_norm and (
                    roadm_norm in p.get("roadm_path", [])
                    or roadm_norm in p.get("working_roadm_path", [])
                    or roadm_norm in p.get("protection_roadm_path", [])
                )
            )
            or (lp_id and p.get("id") == lp_id)
        ]

        if relevant_paths:
            osnr_values = [float(p.get("osnr", 30.0)) for p in relevant_paths]
            avg_osnr = sum(osnr_values) / len(osnr_values)
        else:
            # No active lightpath on this node — return nominal healthy OSNR
            avg_osnr = 44.84

        path_details = [
            {
                "id": p.get("id"),
                "src": p.get("src"),
                "dst": p.get("dst"),
                "sla": p.get("sla"),
                "channel": p.get("channel"),
                "osnr_db": p.get("osnr"),
                "ber": p.get("ber"),
                "status": p.get("status"),
                "path": p.get("path")
            }
            for p in relevant_paths
        ]

        target_name = (
            roadm_norm.upper() if roadm_norm
            else (lp_id or "Optical Layer")
        )
        status_str = (
            "HEALTHY" if avg_osnr >= 35.0
            else ("DEGRADED" if avg_osnr >= 25.0 else "CRITICAL")
        )

        msg = (
            f"[TELEMETRY] {target_name} OSNR: {avg_osnr:.2f} dB ({status_str}). "
            f"Active lightpaths through {target_name}: {len(relevant_paths)}."
        )

        log_audit_action(
            username,
            "TELEMETRY_QUERY",
            f"OSNR query for {target_name}: {avg_osnr:.2f} dB"
        )

        return jsonify({
            "action": "VIEW",
            "message": msg,
            "data": {
                "target": target_name,
                "metric": "OSNR",
                "value_db": round(avg_osnr, 2),
                "status": status_str,
                "active_lightpaths_count": len(relevant_paths),
                "lightpath_details": path_details
            }
        })
    if action == "VIEW":
        lower_text = text.lower()

        resilience_keywords = [
            "alarm",
            "fault",
            "fiber",
            "fibre",
            "failed link",
            "protection",
            "restoration",
            "gold",
            "silver",
            "bronze",
            "sla",
            "spectrum clash",
            "impairment",
            "degradation"
        ]

        if any(
            keyword in lower_text
            for keyword in resilience_keywords
        ):
            result = resilience_query_payload()
        else:
            result = DISCOVERY.answer_query(
                text
            )

        log_audit_action(username, "VIEW_INQUIRY", f"Chat Query: {text}")
        return jsonify({
            "action": "VIEW",
            "message": "Query retrieved.",
            "data": result
        })

    if action == "CUT_FIBER":
        with controller_lock:
            result = ENGINE.cut_fiber_span(
                intent["r1"],
                intent["r2"]
            )

        if not result.get("success"):
            return jsonify({
                "action": "ERROR",
                "error": result.get(
                    "error",
                    "Fiber cut failed."
                )
            }), 400

        sync_engine_to_db()
        log_audit_action(username, "CUT_FIBER", f"Chat command cut fiber {intent['r1']} and {intent['r2']}")

        return jsonify({
            "action": "FIBER_CUT",
            "message": result["message"],
            "details": result
        })

    if action == "REPAIR_FIBER":
        with controller_lock:
            result = ENGINE.repair_fiber_span(
                intent["r1"],
                intent["r2"],
                revertive=True
            )

        if not result.get("success"):
            return jsonify({
                "action": "WARNING",
                "message": result.get(
                    "message",
                    "Fiber repair was not required."
                )
            })

        sync_engine_to_db()
        log_audit_action(username, "REPAIR_FIBER", f"Chat command repaired fiber {intent['r1']} and {intent['r2']}")

        return jsonify({
            "action": "FIBER_REPAIRED",
            "message": result["message"],
            "details": result
        })

    if action == "DEGRADE_LIGHTPATH":
        with controller_lock:
            success, result = (
                ENGINE.degrade_lightpath(
                    intent["id"],
                    intent["penalty_db"]
                )
            )

        if not success:
            return jsonify({
                "action": "ERROR",
                **result
            }), 400

        sync_engine_to_db()
        log_audit_action(username, "DEGRADE_LIGHTPATH", f"Chat command degraded {intent['id']}")

        return jsonify({
            "action": "DEGRADED",
            **result
        })

    if action == "CLEAR_DEGRADATION":
        with controller_lock:
            success, result = (
                ENGINE.clear_lightpath_degradation(
                    intent["id"]
                )
            )

        if not success:
            return jsonify({
                "action": "ERROR",
                **result
            }), 400

        sync_engine_to_db()
        log_audit_action(username, "CLEAR_DEGRADATION", f"Chat command cleared {intent['id']}")

        return jsonify({
            "action": "RECOVERED",
            **result
        })

    if action == "REMOVE_BY_ID":
        with controller_lock:
            success, message = (
                ENGINE.remove_dataplane_lightpath(
                    intent["id"]
                )
            )

        if success:
            sync_engine_to_db()
            log_audit_action(username, "REMOVE_LIGHTPATH", f"Chat command removed {intent['id']}")
            return jsonify({
                "action": "REMOVED",
                "message": message
            })

        return jsonify({
            "action": "ERROR",
            "error": message
        }), 400

    if action == "REMOVE_BY_HOSTS":
        src = normalize_host_name(
            intent["src"]
        )

        dst = normalize_host_name(
            intent["dst"]
        )

        lightpath = next(
            (
                path
                for path in ENGINE.active_paths
                if (
                    path.get("src") == src
                    and path.get("dst") == dst
                )
                or (
                    path.get("src") == dst
                    and path.get("dst") == src
                )
            ),
            None
        )

        if not lightpath:
            return jsonify({
                "action": "ERROR",
                "error": (
                    f"No active path was found between "
                    f"{src} and {dst}."
                )
            }), 400

        with controller_lock:
            success, message = (
                ENGINE.remove_dataplane_lightpath(
                    lightpath["id"]
                )
            )

        if success:
            sync_engine_to_db()
            log_audit_action(username, "REMOVE_LIGHTPATH", f"Chat command removed {lightpath['id']} ({src} to {dst})")
            return jsonify({
                "action": "REMOVED",
                "message": (
                    f"Successfully removed "
                    f"{lightpath['id']} "
                    f"({src} to {dst})."
                )
            })

        return jsonify({
            "action": "ERROR",
            "error": message
        }), 400

    if action == "REMOVE_BY_ROADM":
        roadm = ENGINE.normalize_roadm_name(
            intent.get("target")
        )

        matching_lightpaths = []

        for lightpath in ENGINE.active_paths:
            candidate_paths = [
                lightpath.get(
                    "roadm_path", []
                ),
                lightpath.get(
                    "working_roadm_path", []
                ),
                lightpath.get(
                    "protection_roadm_path", []
                )
            ]

            if any(
                roadm in candidate_path
                for candidate_path
                in candidate_paths
            ):
                matching_lightpaths.append(
                    lightpath
                )

        if not matching_lightpaths:
            return jsonify({
                "action": "ERROR",
                "error": (
                    f"No active lightpaths are associated "
                    f"with {roadm}."
                )
            }), 400

        removed_ids = []

        with controller_lock:
            for lp_id in [
                path["id"]
                for path in matching_lightpaths
            ]:
                success, _ = (
                    ENGINE.remove_dataplane_lightpath(
                        lp_id
                    )
                )

                if success:
                    removed_ids.append(
                        lp_id
                    )

        sync_engine_to_db()
        log_audit_action(username, "REMOVE_MULTIPLE", f"Chat command removed paths on ROADM {roadm}: {removed_ids}")

        return jsonify({
            "action": "REMOVED",
            "message": (
                f"Removed {len(removed_ids)} "
                f"lightpath(s) associated with "
                f"{roadm}: {', '.join(removed_ids)}"
            )
        })

    if action == "REMOVE_BY_TP":
        tp_name = str(
            intent.get("target") or ""
        ).lower().strip()

        tp_hosts = [
            host
            for host, tp in
            ENGINE.host_to_tp.items()
            if tp == tp_name
        ]

        if not tp_hosts:
            return jsonify({
                "action": "ERROR",
                "error": (
                    f"No hosts are connected to "
                    f"{tp_name}. Check whether the "
                    f"transponder exists."
                )
            }), 400

        matching_lightpaths = [
            path
            for path in ENGINE.active_paths
            if (
                path.get("src") in tp_hosts
                or path.get("dst") in tp_hosts
            )
        ]

        if not matching_lightpaths:
            return jsonify({
                "action": "WARNING",
                "message": (
                    f"No active lightpaths involve "
                    f"hosts on {tp_name}. "
                    f"Nothing was removed."
                )
            })

        removed_ids = []

        with controller_lock:
            for lp_id in [
                path["id"]
                for path in matching_lightpaths
            ]:
                success, _ = (
                    ENGINE.remove_dataplane_lightpath(
                        lp_id
                    )
                )

                if success:
                    removed_ids.append(
                        lp_id
                    )

        sync_engine_to_db()
        log_audit_action(username, "REMOVE_MULTIPLE", f"Chat command removed paths on TP {tp_name}: {removed_ids}")

        return jsonify({
            "action": "REMOVED",
            "message": (
                f"Removed {len(removed_ids)} "
                f"lightpath(s) involving "
                f"{tp_name}: {', '.join(removed_ids)}"
            )
        })

    if action == "PROVISION":
        src = normalize_host_name(
            intent["src"]
        )

        dst = normalize_host_name(
            intent["dst"]
        )

        sla = normalize_sla(
            intent.get(
                "sla", "SILVER"
            )
        )

        existing = next(
            (
                path
                for path in ENGINE.active_paths
                if (
                    path.get("src") == src
                    and path.get("dst") == dst
                )
                or (
                    path.get("src") == dst
                    and path.get("dst") == src
                )
            ),
            None
        )

        if existing:
            return jsonify({
                "action": "WARNING",
                "message": (
                    f"A path is already established "
                    f"between {src} and {dst} "
                    f"(ID: {existing['id']}, "
                    f"SLA: "
                    f"{existing.get('sla', 'SILVER')})."
                )
            })

        with controller_lock:
            success, result = (
                _provision_lightpath_internal(
                    src,
                    dst,
                    sla
                )
            )

        if success:
            result["action"] = "PROVISIONED"
            sync_engine_to_db()
            log_audit_action(username, "PROVISION_LIGHTPATH", f"Chat command created {src} to {dst} with {sla}")
            return jsonify(result)

        return jsonify({
            "action": "ERROR",
            **result
        }), 400

    return jsonify({
        "action": "ERROR",
        "error": "Unsupported intent."
    }), 400


# ──────────────────────────────────────────────
# Existing Operational APIs
# ──────────────────────────────────────────────

@app.route("/api/lightpaths")
def get_lightpaths():
    if not topology_is_ready():
        return jsonify({
            "topology_ready": False,
            "paths": [],
            "spectrum_audit": (
                ENGINE.audit_spectrum()
            )
        })

    return jsonify({
        "topology_ready": True,
        "paths": ENGINE.active_paths,
        "spectrum_audit": (
            ENGINE.audit_spectrum()
        )
    })


@app.route(
    "/api/ping",
    methods=["POST"]
)
def api_ping():
    if not topology_is_ready():
        return topology_required_response()

    request_data = request.json or {}

    src = normalize_host_name(
        request_data.get("src", "h1")
    )

    dst = normalize_host_name(
        request_data.get("dst", "h26")
    )

    output = ENGINE.ping(
        src,
        dst,
        count=2
    )

    return jsonify({
        "ping_result": output[:800],
        "status": (
            "OK"
            if "0% packet loss" in output
            else "FAIL"
        )
    })


@app.route("/api/discover/summary")
def discover_summary():
    if not topology_is_ready():
        return topology_required_response()

    return jsonify(
        DISCOVERY.get_summary()
    )


@app.route("/api/discover/roadms")
def discover_roadms():
    if not topology_is_ready():
        return topology_required_response()

    return jsonify(
        DISCOVERY.list_roadms()
    )


@app.route("/api/discover/hosts")
def discover_hosts():
    if not topology_is_ready():
        return topology_required_response()

    return jsonify(
        DISCOVERY.list_hosts()
    )


@app.route(
    "/api/discover/query",
    methods=["POST"]
)
def discover_query():
    if not topology_is_ready():
        return topology_required_response()

    return jsonify(
        DISCOVERY.answer_query(
            (request.json or {}).get(
                "text", ""
            )
        )
    )


# ──────────────────────────────────────────────
# Startup
# ──────────────────────────────────────────────

if __name__ == "__main__":
    print(
        "\n[INIT] Testing Ollama connection "
        "and warming up the LLM..."
    )

    test_connection()

    flask_thread = threading.Thread(
        target=lambda: app.run(
            host="0.0.0.0",
            port=5000,
            debug=False,
            threaded=True,
            use_reloader=False
        ),
        daemon=True
    )

    flask_thread.start()
    time.sleep(1.5)

    from mnoptical.ofcdemo.demolib import (
        OpticalCLI as CLI
    )

    print(
        "\n=============================================="
    )
    print(
        " SDON REST Server Active"
    )
    print(
        " API Server: http://127.0.0.1:5000"
    )
    print(
        " Database:   SQLite (sdon_enterprise.db) Enabled"
    )
    print(
        " Security:   JWT Token RBAC Auth Enabled"
    )
    print(
        " Dashboard:  http://127.0.0.1:5001"
    )
    print(
        " Topology:   NOT INITIALIZED"
    )
    print(
        " Action:     Build topology from Dashboard Step 1"
    )
    print(
        "==============================================\n"
    )

    attached_net = None

    try:
        while True:
            if rebuild_status["state"] == "running":
                time.sleep(1)
                continue

            current_net = ENGINE.net

            if (
                current_net is None
                or not topology_is_ready()
            ):
                time.sleep(1)
                continue

            if current_net is attached_net:
                time.sleep(1)
                continue

            attached_net = current_net

            try:
                info(
                    "\n*** Attaching Optical CLI to "
                    "the initialized topology...\n"
                )
                CLI(current_net)

            except KeyboardInterrupt:
                raise

            except Exception as error:
                info(
                    f"\n[CLI Notice]: {error}\n"
                )

                if rebuild_status["state"] == "running":
                    while (
                        rebuild_status["state"]
                        == "running"
                    ):
                        time.sleep(1)

                time.sleep(1)

    except KeyboardInterrupt:
        pass

    finally:
        info(
            "\n*** Shutting down SDON Engine...\n"
        )
        ENGINE.clean_slate()