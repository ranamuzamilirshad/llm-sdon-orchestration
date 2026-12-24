#!/usr/bin/env python3
"""
llm_client.py (v6) - LLM intent parser for the SDON controller.

Primary model:  qwen2.5:3b   (env SDON_PRIMARY_MODEL)
Fallback model: llama3.1:8b  (env SDON_FALLBACK_MODEL)

v3: both models get the same short instruction, the same few-shot examples as
chat turns, and JSON-schema constrained decoding through Ollama /api/chat.
v4: the model first writes question_cue and request_type and only then the
intent; anything but COMMAND is read-only.
v5: a call that fails (HTTP error, lost connection, timeout) is retried, for
every model. The controller, not the model, checks that a command is complete.
v6: the model writes each device once, in the list "targets", and names the
"object" of the command. The controller sorts the targets by type (h, r, tp, LP),
so a model can no longer leave a field out or use the wrong field.
None of the examples is taken from any benchmark test set.
"""
import json
import os
import re
import time

import requests

# Set SDON_LLM_HOST to change the VM1 address without editing code.
VM1_IP = os.environ.get("SDON_LLM_HOST", "192.168.249.128")
OLLAMA_URL = f"http://{VM1_IP}:11434/api/generate"
OLLAMA_CHAT_URL = f"http://{VM1_IP}:11434/api/chat"

PRIMARY_MODEL = os.environ.get("SDON_PRIMARY_MODEL", "qwen2.5:3b")
FALLBACK_MODEL = os.environ.get("SDON_FALLBACK_MODEL", "llama3.1:8b")
# v4: optional larger Qwen, used only by the "llm_qwen7" benchmark mode.
QWEN_LARGE_MODEL = os.environ.get("SDON_QWEN_LARGE_MODEL", "qwen2.5:7b")

# CPU-only VM: the first call also loads the model and reads the prompt.
PRIMARY_TIMEOUT = int(os.environ.get("SDON_PRIMARY_TIMEOUT", "600"))
FALLBACK_TIMEOUT = int(os.environ.get("SDON_FALLBACK_TIMEOUT", "600"))
NUM_CTX = int(os.environ.get("SDON_NUM_CTX", "8192"))
NUM_PREDICT = 320
# v5: attempts per model when the CALL fails. A wrong answer is never retried.
CALL_ATTEMPTS = max(1, int(os.environ.get("SDON_CALL_ATTEMPTS", "3")))
RETRY_WAIT_SEC = float(os.environ.get("SDON_RETRY_WAIT", "5"))

INTENT_TYPES = ("PROVISION", "REMOVE", "VIEW", "CUT_FIBER", "REPAIR_FIBER",
                "DEGRADE", "CLEAR_DEGRADATION", "TELEMETRY")

SHARED_PROMPT = """You convert one operator command for an optical network into JSON.
The network has hosts h1..h40, ROADMs r1..r4, transponders tp1..tp40 and lightpaths LP-001, LP-002, ...
Commands may be English, Roman Urdu or a mix, and may contain typos.

Write all seven fields, in this order.

1. question_cue: the words that make the text a question, a hypothetical, a how-to, a negation, a wait or a plan-only request, for example "?", "what if", "can I", "could you", "should", "how", "procedure", "is it possible", "mumkin", "dry run", "simulate only", "do not", "don't", "never", "until", "mat", "kya", "kaise", "tarika", "agar", "sakta", "hoga", "konsi". Use null if there are none. The verb of the operation itself (cut, disable, disconnect, simulate a failure, hata do, take off) is NOT a cue.

2. request_type:
- QUESTION: the text asks something, asks how to do something, or imagines something.
- NO_ACTION: the text says not to do it, to keep things as they are, to wait, or only to simulate or plan.
- COMMAND: everything else. Short texts, unusual verbs and spelling mistakes are still a COMMAND.
Only a COMMAND may change the network. "do not delete LP-020" is NO_ACTION, "how to cut r1 r2" is QUESTION.

3. targets: a list of every device or lightpath in the text, in the same order, written as "h5", "r2", "tp6" or "LP-004". "r1-r2" names two ROADMs: ["r1","r2"]. Use [] if the text names none. Never guess a target.

4. object: what the operation acts on.
- FIBER: a fiber, link, span or cable between two ROADMs.
- SIGNAL: noise, penalty, impairment, degradation, OSNR, signal quality, kharabi.
- LIGHTPATH: a lightpath, path, service, circuit or connection.
- OTHER: anything else.

5. intent_type:
- PROVISION: create / connect / set up / need / bana do / jod do / chahiye a lightpath between two hosts.
- REMOVE: delete / remove / tear down / disconnect / hata do / khatam lightpaths, by lightpath id, host pair, ROADM or transponder.
- CUT_FIBER: the FIBER between two ROADMs goes DOWN: cut / break / fail / disable / disconnect / take down / kaat do / tod do / band kar do.
- REPAIR_FIBER: the FIBER between two ROADMs comes BACK: repair / restore / enable / reconnect / theek karo / chalu karo / jod do.
- DEGRADE: make a lightpath's SIGNAL worse by some dB.
- CLEAR_DEGRADATION: take the noise, penalty or fault off a lightpath's SIGNAL, back to normal. The lightpath stays.
- TELEMETRY: read OSNR, BER, power or signal values.
- VIEW: show, list, status, details, and every QUESTION or NO_ACTION.

6. sla: GOLD, SILVER or BRONZE if the text says it, otherwise null.
7. penalty_db: the dB number of a DEGRADE, otherwise null.

Answer with the JSON object only."""


def _A(intent, targets="", obj="LIGHTPATH", sla=None, db=None, cue=None, rtype=None):
    """One example answer. targets is a space-separated string."""
    if rtype is None:
        rtype = "QUESTION" if cue else "COMMAND"
    return json.dumps({"question_cue": cue, "request_type": rtype, "targets": targets.split(),
                       "object": obj, "intent_type": intent, "sla": sla, "penalty_db": db},
                      separators=(",", ":"))


SHARED_EXAMPLES = [
    # commands
    ("join host 2 and host 17 with gold protection", _A("PROVISION", "h2 h17", sla="GOLD")),
    ("h29 ko h6 se jodna hai, bronze rakhna", _A("PROVISION", "h29 h6", sla="BRONZE")),
    ("i require a silvr circuit, h13 towards h4", _A("PROVISION", "h13 h4", sla="SILVER")),
    ("lnk h32 wth h18", _A("PROVISION", "h32 h18")),
    ("h24 aur h39 ka aapas mein raabta karwa dein", _A("PROVISION", "h24 h39")),
    ("please get rid of lightpath number 7", _A("REMOVE", "LP-007")),
    ("LP-016 has to go", _A("REMOVE", "LP-016")),
    ("wipe out everything passing through roadm 4", _A("REMOVE", "r4")),
    ("r1 ke tamam raste khatam", _A("REMOVE", "r1")),
    ("tp9 pe chalne wale paths saaf karo", _A("REMOVE", "tp9")),
    ("purge every lightpath served by transponder 12", _A("REMOVE", "tp12")),
    ("h21 h3 ka lightpath hatana hai", _A("REMOVE", "h21 h3")),
    ("unlnk h8 h35", _A("REMOVE", "h8 h35")),
    ("simulate a break on the r1 to r2 span", _A("CUT_FIBER", "r1 r2", "FIBER")),
    ("roadm 3 roadm 2 wali cable ko kaat dein", _A("CUT_FIBER", "r3 r2", "FIBER")),
    ("brk r4-r3 fbr", _A("CUT_FIBER", "r4 r3", "FIBER")),
    ("switch off the r2-r1 cable", _A("CUT_FIBER", "r2 r1", "FIBER")),
    ("detach roadm 1 from roadm 4", _A("CUT_FIBER", "r1 r4", "FIBER")),
    ("r2 r3 ka span bund krdo", _A("CUT_FIBER", "r2 r3", "FIBER")),
    ("r4 r3 wala link bahaal kar do", _A("REPAIR_FIBER", "r4 r3", "FIBER")),
    ("the r2-r1 fiber is spliced, put it back in service", _A("REPAIR_FIBER", "r2 r1", "FIBER")),
    ("mnd r1-r4 cabl", _A("REPAIR_FIBER", "r1 r4", "FIBER")),
    ("turn the r3-r2 span on again", _A("REPAIR_FIBER", "r3 r2", "FIBER")),
    ("inject 12 dB of noise into lp 6", _A("DEGRADE", "LP-006", "SIGNAL", db=12)),
    ("LP-010 ka signal 4 db neeche kar do", _A("DEGRADE", "LP-010", "SIGNAL", db=4)),
    ("make lp 13 noisier, 6 db should do", _A("DEGRADE", "LP-013", "SIGNAL", db=6)),
    ("LP-002 wapas pehle jaisa kar do", _A("CLEAR_DEGRADATION", "LP-002", "SIGNAL")),
    ("lift the noise from LP-011", _A("CLEAR_DEGRADATION", "LP-011", "SIGNAL")),
    ("LP-015 ka fault door kar dein", _A("CLEAR_DEGRADATION", "LP-015", "SIGNAL")),
    # read requests
    ("tell me the signal quality at roadm 3", _A("TELEMETRY", "r3", "SIGNAL")),
    ("which lightpaths use roadm 1", _A("VIEW", "r1")),
    # questions, how-to, hypotheticals: never change the network
    ("suppose r3 r4 ka cable toot jaye, services ka kya banega?", _A("VIEW", "r3 r4", "FIBER", cue="suppose ... kya banega?")),
    ("what if the roadm 1 to roadm 2 link fails", _A("VIEW", "r1 r2", "FIBER", cue="what if")),
    ("can i set up bronze between h31 and h16", _A("VIEW", "h31 h16", cue="can i")),
    ("could you wipe LP-014", _A("VIEW", "LP-014", cue="could you")),
    ("would it be ok to link h4 with h9 later", _A("VIEW", "h4 h9", cue="would it be ok")),
    ("how do i inject noise on lp 9", _A("VIEW", "LP-009", "SIGNAL", cue="how do i")),
    ("how to clear every path of tp7", _A("VIEW", "tp7", cue="how to")),
    ("steps for cutting the r4-r1 span", _A("VIEW", "r4 r1", "FIBER", cue="steps for")),
    ("is it possible to bring the r4 r3 span back", _A("VIEW", "r4 r3", "FIBER", cue="is it possible")),
    ("should we drop LP-015 tonight", _A("VIEW", "LP-015", cue="should we")),
    ("kya hum tp5 ke saare paths hata sakte hain", _A("VIEW", "tp5", cue="kya ... sakte")),
    ("h7 h33 ko jodna mumkin hai kya", _A("VIEW", "h7 h33", cue="mumkin hai kya")),
    ("agar LP-012 pe 20 db penalty lagaen to kya hoga", _A("VIEW", "LP-012", "SIGNAL", cue="agar ... kya hoga")),
    ("r3 r2 fiber kaatne ka tareeqa batao", _A("VIEW", "r3 r2", "FIBER", cue="tareeqa")),
    # negation, wait, plan only: never change the network
    ("leave LP-008 alone, do not delete it", _A("VIEW", "LP-008", cue="do not", rtype="NO_ACTION")),
    ("don't join h12 and h30 yet", _A("VIEW", "h12 h30", cue="don't", rtype="NO_ACTION")),
    ("never cut r2 r1, it must stay up", _A("VIEW", "r2 r1", "FIBER", cue="never", rtype="NO_ACTION")),
    ("just a dry run: remove the tp11 paths", _A("VIEW", "tp11", cue="dry run", rtype="NO_ACTION")),
    ("LP-018 ko mat chhedna, chalta rahe", _A("VIEW", "LP-018", cue="mat", rtype="NO_ACTION")),
    # no target named: still a command, but the list stays empty
    ("disconnect the old circuit", _A("REMOVE")),
    ("set up bronze starting at h11", _A("PROVISION", "h11", sla="BRONZE")),
    ("wo wala cable tod do", _A("CUT_FIBER", obj="FIBER")),
]


OBJECT_TYPES = ("FIBER", "SIGNAL", "LIGHTPATH", "OTHER")
INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "question_cue": {"type": ["string", "null"]},
        "request_type": {"type": "string", "enum": ["COMMAND", "QUESTION", "NO_ACTION"]},
        "targets": {"type": "array", "items": {"type": "string"}},
        "object": {"type": "string", "enum": list(OBJECT_TYPES)},
        "intent_type": {"type": "string", "enum": list(INTENT_TYPES)},
        "sla": {"type": ["string", "null"], "enum": ["GOLD", "SILVER", "BRONZE", None]},
        "penalty_db": {"type": ["number", "null"]},
    },
    "required": ["question_cue", "request_type", "targets", "object", "intent_type", "sla", "penalty_db"],
}


def _extract_json(raw):
    raw = re.sub(r"```json\s*", "", raw)
    raw = re.sub(r"```\s*", "", raw)
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    return json.loads(match.group(0) if match else raw)


def build_messages(user_text):
    messages = [{"role": "system", "content": SHARED_PROMPT}]
    for text, answer in SHARED_EXAMPLES:
        messages.append({"role": "user", "content": text})
        messages.append({"role": "assistant", "content": answer})
    messages.append({"role": "user", "content": user_text})
    return messages


def call_chat_model(model_name, user_text, timeout_sec):
    """One Ollama chat call with few-shot turns and JSON-schema output."""
    payload = {
        "model": model_name, "messages": build_messages(user_text), "stream": False,
        "keep_alive": "60m", "format": INTENT_SCHEMA,
        "options": {"temperature": 0.0, "seed": 0, "num_predict": NUM_PREDICT, "num_ctx": NUM_CTX},
    }
    response = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout_sec)
    if response.status_code == 400:
        # Older Ollama without JSON-schema support: plain JSON mode.
        payload["format"] = "json"
        response = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout_sec)
    response.raise_for_status()
    body = response.json()
    raw_full = body.get("message", {}).get("content", "").strip()
    used = int(body.get("prompt_eval_count") or 0)
    if used + NUM_PREDICT > NUM_CTX:
        print(f"[LLM] WARNING: prompt uses {used} of {NUM_CTX} tokens, raise SDON_NUM_CTX")
    try:
        intent = _extract_json(raw_full)
    except json.JSONDecodeError as e:
        raise json.JSONDecodeError(f"{e.msg}; raw={raw_full[:300]!r}", e.doc, e.pos)
    intent_type = str(intent.get("intent_type") or "VIEW").upper()
    if intent_type not in INTENT_TYPES:
        intent_type = "VIEW"
    intent["intent_type"] = intent_type
    intent["_raw"] = raw_full
    return intent


def _call(model_name, user_text):
    timeout = PRIMARY_TIMEOUT if model_name == PRIMARY_MODEL else FALLBACK_TIMEOUT
    return call_chat_model(model_name, user_text, timeout)


def _default(error=None):
    result = {"intent_type": "VIEW", "action": "SHOW_SUMMARY", "src": None, "dst": None,
              "target": None, "lp_id": None, "_source": "FALLBACK_DEFAULT"}
    if error:
        result["_error"] = error
    return result


def parse_intent_with_llm(user_text, only_model=None):
    """
    Hybrid use: try PRIMARY_MODEL, then FALLBACK_MODEL, else a safe VIEW.
    Benchmark use (only_model): exactly one model, no fallback.
    """
    cleaned = str(user_text or "").strip()
    if not cleaned:
        result = _default()
        result["_source"] = "DEFAULT"
        return result

    given_up = set()
    models = [only_model] if only_model else [PRIMARY_MODEL, FALLBACK_MODEL]
    last_error = None
    call_errors = []
    # v5: every model gets the same number of attempts when the call itself
    # fails. An answer that arrived, right or wrong, is final.
    for model, attempt in [(m, a) for m in models for a in range(1, CALL_ATTEMPTS + 1)]:
        if model in given_up:
            continue
        if attempt > 1:
            time.sleep(RETRY_WAIT_SEC)
        try:
            result = _call(model, cleaned)
            result["_source"] = f"LLM:{model}"
            result["_attempts"] = attempt
            result["_call_errors"] = call_errors
            print(f"[LLM] {model} -> {result.get('intent_type')}")
            return result
        except requests.exceptions.ConnectionError:
            last_error = f"Ollama unreachable at {OLLAMA_CHAT_URL}"
        except requests.exceptions.Timeout:
            last_error = f"{model} timed out"
        except json.JSONDecodeError as e:
            last_error = f"{model} returned invalid JSON: {e}"
            given_up.add(model)  # the model did answer
        except Exception as e:
            detail = getattr(getattr(e, "response", None), "text", "") or ""
            last_error = f"{model} error: {e} {detail[:200]}".strip()
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status is not None and status < 500:
                given_up.add(model)  # e.g. 404: the model is not pulled
        call_errors.append(last_error)
        print(f"[LLM] {last_error} (attempt {attempt}/{CALL_ATTEMPTS})")

    print("[LLM] no model answered, defaulting to VIEW")
    result = _default(last_error)
    result["_call_errors"] = call_errors
    return result


def test_connection():
    """Check that Ollama on VM1 answers and load the primary model into RAM."""
    try:
        r = requests.get(f"http://{VM1_IP}:11434/api/tags", timeout=5)
        if r.status_code != 200:
            return False
        names = [m.get("name", "") for m in r.json().get("models", [])]
        print(f"[LLM] Ollama connected. Available models: {names}")
        for model in (PRIMARY_MODEL, FALLBACK_MODEL, QWEN_LARGE_MODEL):
            if not any(n == model or n.startswith(model + ":") for n in names):
                print(f"[LLM] WARNING: {model} is not pulled on VM1 (ollama pull {model})")
        # The long few-shot prompt takes a few minutes to load on a CPU-only
        # VM the first time, so the warm-up runs in the background and the
        # server starts at once. Ollama keeps the prompt cached afterwards.
        def _warm():
            try:
                call_chat_model(PRIMARY_MODEL, "show status", PRIMARY_TIMEOUT)
                print(f"[LLM] {PRIMARY_MODEL} is warm and ready.")
            except Exception as e:
                print(f"[LLM] Warmup skipped/failed: {e}")
        print(f"[LLM] Warming up {PRIMARY_MODEL} in the background (can take 2-5 minutes) ...")
        import threading
        threading.Thread(target=_warm, daemon=True).start()
        return True
    except Exception as e:
        print(f"[LLM] Connection test failed: {e}")
        return False
