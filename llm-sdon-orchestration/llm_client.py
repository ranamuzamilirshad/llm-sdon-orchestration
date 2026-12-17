#!/usr/bin/env python3
"""
llm_client.py — Dual-Model Intent Classifier with Warmup & CPU Protection
Primary: qwen2.5:3b | Fallback: llama3.2:1b (own prompt + JSON schema)
"""
import requests
import json
import re

import os

# Set SDON_LLM_HOST to change the VM1 address without editing code.
VM1_IP = os.environ.get("SDON_LLM_HOST", "192.168.249.128")
OLLAMA_URL = f"http://{VM1_IP}:11434/api/generate"
PRIMARY_MODEL = "qwen2.5:3b"

PRIMARY_TIMEOUT = 60   # Extended for CPU VM cold-start
FALLBACK_TIMEOUT = 30

SYSTEM_PROMPT = """You are an Optical Network Intent Classifier.
Convert user input into STRICT JSON format only.

Rules:
1. Questions asking HOW to do something ("kya tarika hai", "kaise", "how to", "method", "procedure") MUST ALWAYS be intent_type="VIEW". NEVER PROVISION on questions.
2. Do NOT convert Transponders ("tp1", "tp 1") into Hosts ("h1"). They are different entities.
3. SAFETY CRITICAL: If the query contains "check if", "can I", "can you", "is it possible", "kya kar sakta", "skta hu", it is ALWAYS intent_type="VIEW" — even if it contains words like "remove", "connect", or "delete". The user is ASKING, not COMMANDING.
4. Roman Urdu variations: "kaya" = "kya", "skta" = "sakta", "mn" = "main", "sy" = "se". Treat them identically.

JSON Format:
{
  "intent_type": "PROVISION" | "REMOVE" | "VIEW" | "CUT_FIBER" | "REPAIR_FIBER" | "DEGRADE" | "CLEAR_DEGRADATION" | "TELEMETRY",
  "action": "CONNECT" | "REMOVE_BY_HOSTS" | "REMOVE_BY_ID" | "REMOVE_BY_ROADM" | "REMOVE_BY_TP" | "SHOW_ROADM" | "SHOW_HOSTS" | "SHOW_TP" | "SHOW_SUMMARY" | "CUT" | "REPAIR" | "DEGRADE" | "CLEAR" | "OSNR",
  "src": "h1" or null,
  "dst": "h5" or null,
  "sla": "GOLD" | "SILVER" | "BRONZE" | null,
  "target": "r1" or "tp1" or null,
  "lp_id": "LP-001" or null,
  "r1": "r1" or null,
  "r2": "r4" or null,
  "penalty_db": 15 or null
}

Examples:
"tp 1 aur tp 3 ko connect karne ka kya tarika hai" -> {"intent_type":"VIEW","action":"SHOW_TP","src":null,"dst":null,"sla":null,"target":"tp1","lp_id":null,"r1":null,"r2":null,"penalty_db":null}
"how to connect host 1 to host 5" -> {"intent_type":"VIEW","action":"SHOW_SUMMARY","src":null,"dst":null,"sla":null,"target":null,"lp_id":null,"r1":null,"r2":null,"penalty_db":null}
"connect host 1 to host 5 with gold" -> {"intent_type":"PROVISION","action":"CONNECT","src":"h1","dst":"h5","sla":"GOLD","target":null,"lp_id":null,"r1":null,"r2":null,"penalty_db":null}
"remove h1 to h5" -> {"intent_type":"REMOVE","action":"REMOVE_BY_HOSTS","src":"h1","dst":"h5","sla":null,"target":null,"lp_id":null,"r1":null,"r2":null,"penalty_db":null}
"kya main h1 ka path hata sakta hu" -> {"intent_type":"VIEW","action":"SHOW_HOSTS","src":"h1","dst":null,"sla":null,"target":null,"lp_id":null,"r1":null,"r2":null,"penalty_db":null}
"delete all paths on tp3" -> {"intent_type":"REMOVE","action":"REMOVE_BY_TP","src":null,"dst":null,"sla":null,"target":"tp3","lp_id":null,"r1":null,"r2":null,"penalty_db":null}
"roadm 2 aur roadm 3 ke darmiyan fiber kaat do" -> {"intent_type":"CUT_FIBER","action":"CUT","src":null,"dst":null,"sla":null,"target":null,"lp_id":null,"r1":"r2","r2":"r3","penalty_db":null}
"r2 r3 wali fiber wapas chalu karo" -> {"intent_type":"REPAIR_FIBER","action":"REPAIR","src":null,"dst":null,"sla":null,"target":null,"lp_id":null,"r1":"r2","r2":"r3","penalty_db":null}
"lp 3 ka signal 10 db kharab karo" -> {"intent_type":"DEGRADE","action":"DEGRADE","src":null,"dst":null,"sla":null,"target":null,"lp_id":"LP-003","r1":null,"r2":null,"penalty_db":10}
"lp3 ko normal kar do" -> {"intent_type":"CLEAR_DEGRADATION","action":"CLEAR","src":null,"dst":null,"sla":null,"target":null,"lp_id":"LP-003","r1":null,"r2":null,"penalty_db":null}
"r2 pe osnr kitna hai" -> {"intent_type":"TELEMETRY","action":"OSNR","src":null,"dst":null,"sla":null,"target":"r2","lp_id":null,"r1":null,"r2":null,"penalty_db":null}

Return ONLY valid JSON. No explanation. No extra text.
"""


_NS = {"type": ["string", "null"]}
QWEN_SCHEMA = {
    "type": "object",
    "properties": {
        "intent_type": {"type": "string", "enum": [
            "PROVISION", "REMOVE", "VIEW", "CUT_FIBER", "REPAIR_FIBER",
            "DEGRADE", "CLEAR_DEGRADATION", "TELEMETRY"]},
        "action": _NS, "src": _NS, "dst": _NS,
        "sla": {"type": ["string", "null"], "enum": ["GOLD", "SILVER", "BRONZE", None]},
        "target": _NS, "lp_id": _NS, "r1": _NS, "r2": _NS,
        "penalty_db": {"type": ["number", "null"]},
    },
    "required": ["intent_type", "action", "src", "dst", "sla", "target",
                 "lp_id", "r1", "r2", "penalty_db"],
}


def call_single_model(model_name, user_text, timeout_sec):
    """Call one Ollama model and parse JSON response."""
    payload = {
        "model": model_name,
        "prompt": f"{SYSTEM_PROMPT}\nUser: \"{user_text}\"\nJSON Output:",
        "stream": False,
        "keep_alive": "60m",
        "format": QWEN_SCHEMA,  # v2: JSON-schema constrained output
        "options": {
            "temperature": 0.0,
            "num_predict": 256
        }
    }

    response = requests.post(OLLAMA_URL, json=payload, timeout=timeout_sec)
    if response.status_code == 400:
        payload["format"] = "json"  # older Ollama without schema support
        response = requests.post(OLLAMA_URL, json=payload, timeout=timeout_sec)
    response.raise_for_status()

    raw = response.json().get("response", "").strip()
    raw_full = raw  # kept for the intent log

    # Clean markdown code blocks if any
    raw = re.sub(r"```json\s*", "", raw)
    raw = re.sub(r"```\s*", "", raw)

    # Extract JSON object
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        raw = match.group(0)

    intent = json.loads(raw)

    # Validate intent_type
    intent_type = intent.get("intent_type", "VIEW").upper()
    if intent_type not in [
        "PROVISION", "REMOVE", "VIEW", "CUT_FIBER", "REPAIR_FIBER",
        "DEGRADE", "CLEAR_DEGRADATION", "TELEMETRY"
    ]:
        intent_type = "VIEW"
    intent["intent_type"] = intent_type
    intent["_raw"] = raw_full

    return intent


# ---------------------------------------------------------------------------
# Llama (small fallback model) settings.
# Llama 3.2-1B copied the first long example of SYSTEM_PROMPT and often ran out
# of tokens before closing its JSON. It therefore gets its own short prompt,
# few-shot examples as chat turns (none of them taken from experiments/testset.csv),
# and JSON-schema constrained decoding, which forces valid JSON with a valid
# intent_type. Qwen keeps SYSTEM_PROMPT unchanged.
# ---------------------------------------------------------------------------
FALLBACK_MODEL = os.environ.get("SDON_FALLBACK_MODEL", "llama3.2:1b")
LLAMA_TIMEOUT = int(os.environ.get("SDON_LLAMA_TIMEOUT", "120"))
OLLAMA_CHAT_URL = f"http://{VM1_IP}:11434/api/chat"

LLAMA_PROMPT = """You convert one operator command for an optical network into JSON.
Choose intent_type:
- PROVISION: create / connect / set up / bana do / jod do a path between two hosts (src, dst, sla).
- REMOVE: delete / remove / hatao / khatam a lightpath (lp_id), a host pair (src, dst), a ROADM (target r#) or a transponder (target tp#).
- CUT_FIBER: cut / break / kaat do / tor do the fiber between two ROADMs (r1, r2).
- REPAIR_FIBER: repair / restore / theek karo the fiber between two ROADMs (r1, r2).
- DEGRADE: add an OSNR penalty or noise to a lightpath (lp_id, penalty_db).
- CLEAR_DEGRADATION: remove the penalty, make the lightpath normal again (lp_id).
- TELEMETRY: asks for OSNR, BER, power or signal quality (target or lp_id).
- VIEW: any question (what if, can I, is it possible, kya ... sakta, kya hoga, ?), show/list/status requests, and incomplete requests.
Hosts are h1..h40, ROADMs r1..r4, lightpaths LP-001 style. Use null for unused fields.
Answer with the JSON object only."""

LLAMA_EXAMPLES = [
    ('join host 2 and host 17 with gold protection', '{"intent_type":"PROVISION","src":"h2","dst":"h17","sla":"GOLD","target":null,"lp_id":null,"r1":null,"r2":null,"penalty_db":null}'),
    ('h29 ko h6 se jodna hai, bronze rakhna', '{"intent_type":"PROVISION","src":"h29","dst":"h6","sla":"BRONZE","target":null,"lp_id":null,"r1":null,"r2":null,"penalty_db":null}'),
    ('please get rid of lightpath number 7', '{"intent_type":"REMOVE","src":null,"dst":null,"sla":null,"target":null,"lp_id":"LP-007","r1":null,"r2":null,"penalty_db":null}'),
    ('wipe out everything passing through roadm 4', '{"intent_type":"REMOVE","src":null,"dst":null,"sla":null,"target":"r4","lp_id":null,"r1":null,"r2":null,"penalty_db":null}'),
    ('simulate a break on the r1 to r2 span', '{"intent_type":"CUT_FIBER","src":null,"dst":null,"sla":null,"target":null,"lp_id":null,"r1":"r1","r2":"r2","penalty_db":null}'),
    ('r4 r3 wala link bahaal kar do', '{"intent_type":"REPAIR_FIBER","src":null,"dst":null,"sla":null,"target":null,"lp_id":null,"r1":"r4","r2":"r3","penalty_db":null}'),
    ('inject 12 dB of noise into lp 6', '{"intent_type":"DEGRADE","src":null,"dst":null,"sla":null,"target":null,"lp_id":"LP-006","r1":null,"r2":null,"penalty_db":12}'),
    ('LP-002 wapas pehle jaisa kar do', '{"intent_type":"CLEAR_DEGRADATION","src":null,"dst":null,"sla":null,"target":null,"lp_id":"LP-002","r1":null,"r2":null,"penalty_db":null}'),
    ('tell me the signal quality at roadm 3', '{"intent_type":"TELEMETRY","src":null,"dst":null,"sla":null,"target":"r3","lp_id":null,"r1":null,"r2":null,"penalty_db":null}'),
    ('suppose r3 r4 ka cable toot jaye, services ka kya banega?', '{"intent_type":"VIEW","src":null,"dst":null,"sla":null,"target":null,"lp_id":null,"r1":null,"r2":null,"penalty_db":null}'),
    ('would it be ok to link h4 with h9 later?', '{"intent_type":"VIEW","src":null,"dst":null,"sla":null,"target":null,"lp_id":null,"r1":null,"r2":null,"penalty_db":null}'),
    ('upgrade that one please', '{"intent_type":"VIEW","src":null,"dst":null,"sla":null,"target":null,"lp_id":null,"r1":null,"r2":null,"penalty_db":null}'),
]

_NULLABLE_STR = {"type": ["string", "null"]}
LLAMA_SCHEMA = {
    "type": "object",
    "properties": {
        "intent_type": {"type": "string", "enum": [
            "PROVISION", "REMOVE", "CUT_FIBER", "REPAIR_FIBER", "DEGRADE",
            "CLEAR_DEGRADATION", "TELEMETRY", "VIEW"]},
        "src": _NULLABLE_STR, "dst": _NULLABLE_STR,
        "sla": {"type": ["string", "null"], "enum": ["GOLD", "SILVER", "BRONZE", None]},
        "target": _NULLABLE_STR, "lp_id": _NULLABLE_STR,
        "r1": _NULLABLE_STR, "r2": _NULLABLE_STR,
        "penalty_db": {"type": ["number", "null"]},
    },
    "required": ["intent_type", "src", "dst", "sla", "target", "lp_id", "r1", "r2", "penalty_db"],
}


def _extract_json(raw):
    raw = re.sub(r"```json\s*", "", raw)
    raw = re.sub(r"```\s*", "", raw)
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    return json.loads(match.group(0) if match else raw)


def call_llama_model(model_name, user_text, timeout_sec):
    """Small-model call: short prompt, chat few-shot, JSON-schema output."""
    messages = [{"role": "system", "content": LLAMA_PROMPT}]
    for text, answer in LLAMA_EXAMPLES:
        messages.append({"role": "user", "content": text})
        messages.append({"role": "assistant", "content": answer})
    messages.append({"role": "user", "content": user_text})
    payload = {
        "model": model_name, "messages": messages, "stream": False,
        "keep_alive": "60m", "format": LLAMA_SCHEMA,
        "options": {"temperature": 0.0, "num_predict": 256},
    }
    response = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout_sec)
    if response.status_code == 400:
        # Older Ollama without JSON-schema support: plain JSON mode.
        payload["format"] = "json"
        response = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout_sec)
    response.raise_for_status()
    raw_full = response.json().get("message", {}).get("content", "").strip()
    try:
        intent = _extract_json(raw_full)
    except json.JSONDecodeError as e:
        raise json.JSONDecodeError(f"{e.msg}; raw={raw_full[:300]!r}", e.doc, e.pos)
    intent_type = str(intent.get("intent_type") or "VIEW").upper()
    if intent_type not in ("PROVISION", "REMOVE", "VIEW", "CUT_FIBER", "REPAIR_FIBER",
                           "DEGRADE", "CLEAR_DEGRADATION", "TELEMETRY"):
        intent_type = "VIEW"
    intent["intent_type"] = intent_type
    intent["_raw"] = raw_full
    return intent


def _call(model_name, user_text, timeout_sec):
    if model_name == FALLBACK_MODEL or model_name.startswith("llama"):
        return call_llama_model(model_name, user_text, max(timeout_sec, LLAMA_TIMEOUT))
    return call_single_model(model_name, user_text, timeout_sec)



def parse_intent_with_llm(user_text, only_model=None):
    """
    Try primary model (qwen2.5:3b) first.
    If it fails → try fallback (llama3.2:1b).
    If both fail → return safe VIEW default.
    """
    cleaned = user_text.strip()
    if not cleaned:
        return {"intent_type": "VIEW", "action": "SHOW_SUMMARY",
                "src": None, "dst": None, "target": None,
                "lp_id": None, "_source": "DEFAULT"}

    # --- Benchmark mode: use exactly one model, no fallback ---
    if only_model:
        try:
            result = _call(only_model, cleaned, PRIMARY_TIMEOUT)
            result["_source"] = f"LLM:{only_model}"
            return result
        except Exception as e:
            print(f"[LLM] {only_model} error: {e}")
            return {"intent_type": "VIEW", "action": "SHOW_SUMMARY",
                    "src": None, "dst": None, "target": None,
                    "lp_id": None, "_source": "FALLBACK_DEFAULT",
                    "_error": str(e)}

    # --- Try Primary Model (qwen2.5:3b) ---
    try:
        result = call_single_model(PRIMARY_MODEL, cleaned, timeout_sec=PRIMARY_TIMEOUT)
        result["_source"] = f"LLM:{PRIMARY_MODEL}"
        print(f"[LLM] {PRIMARY_MODEL} -> {result.get('intent_type')}")
        return result

    except requests.exceptions.ConnectionError:
        print(f"[LLM] Ollama server unreachable at {OLLAMA_URL}")
    except requests.exceptions.Timeout:
        print(f"[LLM] {PRIMARY_MODEL} timed out (> {PRIMARY_TIMEOUT}s), trying fallback...")
    except json.JSONDecodeError as e:
        print(f"[LLM] {PRIMARY_MODEL} returned invalid JSON: {e}")
    except Exception as e:
        print(f"[LLM] {PRIMARY_MODEL} error: {e}")

    # --- Try Fallback Model (llama3.2:1b) ---
    try:
        result = _call(FALLBACK_MODEL, cleaned, FALLBACK_TIMEOUT)
        result["_source"] = f"LLM:{FALLBACK_MODEL}"
        print(f"[LLM] {FALLBACK_MODEL} (fallback) -> {result.get('intent_type')}")
        return result

    except requests.exceptions.ConnectionError:
        print(f"[LLM] Ollama server unreachable at {OLLAMA_URL}")
    except requests.exceptions.Timeout:
        print(f"[LLM] {FALLBACK_MODEL} also timed out")
    except json.JSONDecodeError as e:
        print(f"[LLM] {FALLBACK_MODEL} returned invalid JSON: {e}")
    except Exception as e:
        print(f"[LLM] {FALLBACK_MODEL} error: {e}")

    # --- Both Failed → Safe Default ---
    print("[LLM] Both models failed, defaulting to VIEW")
    return {"intent_type": "VIEW", "action": "SHOW_SUMMARY",
            "src": None, "dst": None, "target": None,
            "lp_id": None, "_source": "FALLBACK_DEFAULT"}


def test_connection():
    """Check if Ollama server is running on VM1 and warm up primary model."""
    try:
        r = requests.get(f"http://{VM1_IP}:11434/api/tags", timeout=5)
        if r.status_code == 200:
            models = r.json().get("models", [])
            model_names = [m.get("name", "") for m in models]
            print(f"[LLM] Ollama connected. Available models: {model_names}")
            
            # Silent warmup call to load qwen2.5:3b into VM RAM
            print(f"[LLM] Warming up {PRIMARY_MODEL} in RAM (please wait a few seconds)...")
            try:
                requests.post(
                    OLLAMA_URL,
                    json={"model": PRIMARY_MODEL, "prompt": "hi", "stream": False, "keep_alive": "60m"},
                    timeout=60
                )
                print(f"[LLM] {PRIMARY_MODEL} is warm and ready in RAM! 🔥")
            except Exception as e:
                print(f"[LLM] Warmup skipped/failed: {e}")
            return True
        return False
    except Exception as e:
        print(f"[LLM] Connection test failed: {e}")
        return False