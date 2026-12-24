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


# ==== V3 RULE HELPERS ====
# v3: typo-tolerant keyword normalization for the rule parser.
# Each word of the command that is not a known command word is compared with
# the command vocabulary (difflib ratio >= 0.75, same first letter, length
# difference <= 2). Common English words and Roman Urdu words are protected,
# so "remote" never becomes "remove". Words with digits (h12, r3, LP-5) are
# never touched. The LLM always receives the original text.
import difflib as _difflib

_V3_VOCAB = set("""
provision provisions connect connects create establish build setup set make add need want give request allocate reserve configure
remove delete disconnect clear destroy drop terminate release cancel wipe purge deprovision decommission
cut sever break broken fail failure snap shut disable down
repair restore recover reconnect fix mend heal revert reset undo enable reinstate
degrade degradation impair impairment inject apply penalty noise reduce lower normal normalize worsen decrease
gold silver bronze sla protection protected
lightpath lightpaths path paths fiber fibre fibers link links span spans cable host hosts roadm roadms transponder transponders
connection connections circuit circuits service services channel channels wavelength
between from what possible feasible show list display status details summary telemetry osnr power signal quality
banao bana bnao jodo jod jodna jor joro jordo hatao hata mita mitao khatam chalu wapas theek chahiye band kaat kaato tod todo tor
teardown
dobara bahaal saaf khali gira girao laga lagao kharab pehle jaisi jaisa tarika batao btao
""".split())
_V3_SHORT_TYPOS = {
    "ct": "cut", "gld": "gold", "wht": "what", "wat": "what", "slvr": "silver",
    "brnz": "bronze", "rmv": "remove", "dlt": "delete", "cnct": "connect",
    "shud": "should", "brake": "break", "shld": "should", "cn": "can", "plz": "please", "pls": "please",
}
_V3_BY_LETTER = {}
for _w in _V3_VOCAB:
    _V3_BY_LETTER.setdefault(_w[0], []).append(_w)
_V3_PROTECTED = set("""
added adder addie addis addo addon adds addy adhd advocate aided alcatel alicante allocated
allocates allocating allocation allotted allstate aly amply apl app appel appl apple appleby
aptly aur baa baad baal baba baca bad bada bade badr bahama bahamas bahn bain baja bak baka bala
bald bama ban banal banana banc banco banda bandai bandar banded bandit bands bandy bane bang
banged bangla bani banjo bank banked banned bans bantam banwa banyan bao bara barak bard barn
baronet bata bataiye batao bea bead beak beaks bean beaten bend bianca bid bil bild bind blanca
bland bleak boland bona bond bone bono bra bracken brad brake bran brand brandi brando brands
brandt brandy bre brea bread breaker breakin breaks breakup bream bren brno broaden broke broker
brokers bron bronte bronzed bronzer bronzes brooke brookes browne browned brownie btao bud bui
builder builds buildup built bund cab cabal cables cadence cae cal cale caleb calle calum
canceled cancels cancer cancers candace candice cane canelo canine canines canned cannes capable
car carle cate cbe cea cedar cesar cha chaise chala chalk chance chancel chances chanel chaney
change changers changes channeled chapel chapels chau cheated cheater chl chu chute circuitry
circulate circulates circus circuses citrate cla clair clara clare clark clary cle clean cleaner
cleared clearer clearly clears cleary cleaver clerk clout coercion collection collections
collects conceal conception conceptions concepts concerts concoction conditions conduction
conducts confide configured configuring confine confines confirm confirmed confuse congestion
congregations conjunction conjure connacht connected connecting connector connectors conned
conner connie connotation connotations consecration consents constructions contacts contention
contents contests contexts continent continents contraction contractions convection convention
conventions convents conversations converts conviction convictions convicts convocation cornet
correction corrections corrects count court crafted crate crater craters crates creamed creamer
crease creases created creates creatine creative creator creature cree cremated crested crete
crust cult cults cunt cunts curable curate curated curt cute cuter cutie cuts dabble dara dawn
deals decade decals deceased declares decommissioned decompression decoration decreased
decreases decreasing decree decreed decrees dedication defamation deflate deflect defrauded
degeneration degraded degrades degrading degrasse degree dele delegate delegation deleted
deletes deltas denigrate dental dentistry deon deplete depleted deposition depression derail
derivation derp desegregation desirable desoto destroyed destroyer destroys detail detailed
detailing detain detainees devils diablo dialed dion diplomacy disabled disables disabling
disbelief disconnected disconnects discontent discontinue discount dismal dismantle dismay
disown disparity dispel displace displaced displaces displayed displays distal divisible doable
doin don dona done dong dons dont doon dope dora dorn dow dowd downed downer downes downey
downgrade downie downs downy drinkable drip droop droopy drops drown drowns dystrophy enabled
enabler enablers enables enviable established establishes faber facial facile fai failed fails
failures fain fair faire fairer fairly faisal fait fal falk fall fallible family farm faro felix
fer fib fibres fibrous fie fiery figure fil file fill fillers film filters finders finer fingers
fir fire fired fires firm firs fishers fiver fixed fixer fixes flail flexible flier fliers foal
foam foil fomo form frail fre fro frog frome fromm froome gaia gao gaol gave gia gian giga gila
gina gio gir girard girl giro gita given givens giver givers gives giveth giza glad goad goal
god gods gol golden goldie golds golf good gould gove gra grab grad graf gram gran gras gray
graz grieve gro haa haan haas haha hai hail hain hal hala hale half hall halo halt hama hana hao
hara hart hast hasta hat hate hath hats haul haut hea head healed healer healey heals health
healy heap hear heat heel heil hel hela held heli hell helm helo help hera herald herbal hinata
hist hoes hogs hoist holt homs honest hons hoot hops hors horst hos hose hoses hosp hoss hosted
hostel hostels hostess hot hota hots hows hoyt hss hst hts impaired impairments impairs impart
imparts impatient impatiently impeachment impediment impediments improvement infect infects
injected injector injects inkjet insect insects inspect jai jails jaise janis jas jiro jis joao
jodi jodie jody johor jojo joked joker jon jonah jonas joo joon jordi jordy jorge jour jsa judo
juror ka kai kaka kal kala kali kama kana kant kanto kao kar kara karat karate karna karo kart
kat kata kate kath kato katy katz kaya ke khaki khalid khalifa khalil ki kia ko kohli kya laa
lag lagana lagi lago lagos lags lagta laguna lain lala lama lana lang lao lara largo last lava
lest lga lian libs lick licks lids lien liens lies lift liga lik like likes lin lina lind line
lines ling linked linker linkin linn lino lint linus linz lion lions lips lis lisa lise lisp
listed listen lister liston lists liszt lit lita lite litt loin loins lois loner lor loser lost
lover low lowe lowered lowers lowery lowes lowry lpga lsat lst luis lust lyin mace mack mackey
mackie made mae mage maia mak maker makers makes makeup maki mako male mame mane mao mare mark
marked marker market markey markle mask masked mata mate maze mead mean med medi meds mein meld
men mena mended mendel mendes mendez meng mens ment menu meta mia miao mica mika mike mila milt
mina mind mint mio mira misa mist mit mite mitra mitral mitt mittal mond mota mta neared necked
ned nee needed needle needs needy neel neet nene nerd nested netted neue neve nie nis noe noi
noire noises noisy noma nominal noose nora norm norma normalcy normalised normalized normalizing
normally normals norman normans normative norse norwalk nos nose nosed noses nosey pact pacts
pah paltry pant pants par part parts pas passable past pasts pat pata patch patches patchy pate
pathos pats patsy pearly peat pee peele pele pelle penal penalties per perfected perfection
permissions persecution phat phs plat plath ple plenty plotted poe poisson poker popsicle por
poser possibly pow powder powders powdery powered powers prat pre precaution precautions precede
precision predicted prediction predictions proceed processions procreation procter production
productions professions profusion project projected projecting projection projections promising
prosecuted prosecuting prosecution prosecutions prospecting protect protecting protections
protective protector protectors protects protege proteins protest protested protester protesting
protracted providing proving provisional proviso provocation prowler pts pug puget pur pure
puree purer purged purges purse quaint qualify qualities quantity rad ram rams rear receiver
receivers recollect reconnected reconvene record recorder recorders recount recovered recovers
recovery rector redstone reduced reduces ree reese reeve reeves rehearse rehearsed reinstall
reinstalled reinstated reinstating reiterate relapse relapsed relays released releases releasing
relegated relevance relies remo remodel remorse remote removal removed remover removes repaid
repaint repaired repairs requested requests requires res resent resents reserved reserves
reserving reservoir resets residue resistant resistor resistors resolve resonator resort
resorted resource resources respect rest restart restarted restated rested resto reston restored
restores restoring rests ret retest retire retort retorted reuse revelry reverb revere revered
reverie reverse reverted reverts revolve revolver revolvers rhoades roa road roadmap roads roald
roam roams rod rods rom roms rove rover rovers saa saab saad saas saba saf safe saga saif saipan
sala salad salafi salah salam salas salma salsa sama san sana sand sands sane sang sani sank
sano sans sansa sant sap sapp saps sara sas sata sats saver sawn saya scala scan scans scent se
sean searches seat seats sect sects seder see seer selma seminal sena sent sentries sep sept
septa ser serie series serine serve served server servers serves serviced servicing servings
servitude seth sethi seti seton sets setups seven several severe severed severn severus sewer
shadow shan shao shat shaw sheer sheet shit shiver shivers sho shoe shoo shop shot shou shout
shouts showed shower shown shows showy shriver shu shui shultz shun shunt shuts sian sieve sign
signage signaled signals sila silas silva silvers silvery simpler sina sinaloa skeet slab slabs
slack slade slag slain slam slams slang slant slap slaps slash slate slats slav slave slavery
slavs slaw slay slays sleet slept sliver sloan slow slut smelt smut sna snag snape snappy snaps
sneer snip snow snp sns soap soho sola solar solver solvers sona sow sown sows spa spain spam
spanish spank spar spas spasm spat spawn spawns spca speer spelt spent spiller spin spinal spins
splat spoiler sprain sprang sps spun stan stans starts startup startups stat states statins
statist stats statue statues stature statuses statute statutes steer stent stepan steve stevie
stiller stow stp straits stratum straus strauss stu stump sugary suit summa summaries summarily
summarise summarize summer summery sup supervise supervises supt survives swan swans swap sweat
sweet swept swerve tabor tak taka tara tarik tee tek tenor terminal terminals terminated
terminates terminating termination terminator termite termites tha the thee theme there these
thi thoda thor thorn thorp three timor toad toads toda today todd toddy todos toed togo told
toledo tomar tomo toned toner too took tool toon toot tora torah torch tore tori torn toro torre
torso tort torts torus tory toto tour toure tours towed tower toyed transducer transducers
transformers transgender transport transporter transporters transports transpose transposed trod
troika tudor tumor tutor und undone undp uno unto waa wait walnut walt wan wand wane wang wani
wank wanted wanton wants wap warn wart was wasn wasnt wasps wat watt wavelengths wean wechat
went wha wham whats wheat whet whip whit whoa wide wie wien wife wile wimp wine wip wiped wiper
wipers wipes wire wise wisp wnt wont wore workmen worn worse worsened worsens wpa wps wraps wren
marammat durust shor short share shore kharabi kami kam ghata ghatao barha barhao mansookh alag nuqs door rabta raabta sahi kamzor nikaal muqarrar rukawat close closed launch start started stop stopped halt
""".split())


def _v3_fix_word(match):
    word = match.group(0)
    if word in _V3_SHORT_TYPOS:
        return _V3_SHORT_TYPOS[word]
    if len(word) < 3 or word in _V3_VOCAB or word in _V3_PROTECTED:
        return word
    close = _difflib.get_close_matches(
        word, _V3_BY_LETTER.get(word[0], []), n=1, cutoff=0.75)
    if close and abs(len(close[0]) - len(word)) <= 2:
        return close[0]
    return word


def v3_normalize(text):
    """Lower-case the command and correct misspelled command words."""
    text = str(text or "").lower().replace('"', "").replace("'", "")
    return re.sub(r"(?<![a-z0-9])[a-z]+(?![a-z0-9])", _v3_fix_word, text)


def _has(pattern, text):
    return bool(re.search(pattern, text))


# Intent keyword patterns (matched on the normalized text, whole words).
V3_PROVISION = (
    r"\b(?:provision\w*|connect|connects|connecting|create|creates|establish\w*|build|"
    r"set\s*up|setup|make|add|bring\s+up|mila\s+do|milao|link\s+up|hook\s+up|spin\s+up|turn\s+up|"
    r"need|want|like|give\s+me|request\w*|allocate|reserve|configure|deploy|route|open|"
    r"laga\s+do|lagao|chala\s+do|rabta|raabta|activate|assign|join|connection\s+kar\w*|start|launch|install|shuru|mila\w*|"
    r"chahiye|chahie|chaiye|jod|jodo|jodna|jod\s+do|jodd|jor|joro|jordo|jor\s+do|"
    r"bana|banao|bnao|banado|bana\s+do|banwa\w*|"
    r"new\s+(?:\w+\s+){0,2}(?:path|lightpath|circuit|service|connection|link))\b"
)
V3_REMOVE = (
    r"\b(?:withdraw|end|tear\s+(?:\S+\s+){1,4}down|(?:take|pull|get)\s+(?:\S+\s+){1,5}off|nahi\s+chahiye|remove\w*|delete\w*|disconnect\w*|clear|tear\s*down|teardown|take\s+down|"
    r"drop|destroy|terminate|kill|release|deprovision|decommission|cancel|get\s+rid|"
    r"wipe|purge|saaf|khatam|band|khali|hatao|hata|hata\s+do|hatwa\w*|mita|mitao|mita\s+do|"
    r"nikal\w*|nikaal\w*|mansookh|scrap|retire|discontinue|close|evacuate|vacate|empty|free|stop|(?:out\s+of|from)\s+service|shut|uda\s+do|udao|clean\s+up|flush|erase|shut\s+down|offline|tod|tod\s+do|tor\s+do|todo|kaat|kaat\s+do)\b"
)
V3_CUT = (
    r"\b(?:cut|cuts|sever\w*|break|breaks|broken|fail|fails|failure|snap|shut|disable|down|take\s+down|"
    r"bring\s+down|tod|todo|tod\s+do|tor|tordo|tor\s+do|thod|kaat|kaato|kat|kat\s+do|"
    r"pull\s+(?:\S+\s+){0,5}out|remove|delete|disconnect|hatao|drop|band|kill|unplug|pull\s+the\s+plug|knock\s+out|isolate|khatam|fault|offline|loss|deactivate|interrupt|outage|block|gira\w*|nikal\w*|nikaal\w*|hata\w*|close|stop|halt|switch\s+off|turn\s+off|alag|out\s+of\s+service)\b"
)
V3_REPAIR = (
    r"\b(?:undo|reverse|repair\w*|fix\w*|mend\w*|restor\w*|recover\w*|reconnect\w*|revert|heal|reinstate|re-?enable|"
    r"bring\s+(?:\S+\s+){0,5}back|working\s+again|back\s+up|back\s+online|up\s+again|up\s+kar\w*|splice\w*|(?:to|in|into)\s+service|theek|thik|marammat|durust|sahi|reactivate|activate|reopen|(?:running|healthy|alive|online)\s+again|bring\s+(?:\S+\s+){1,5}up|chala\w*|enable|switch\s+on|turn\s+on|"
    r"jod|jodo|jod\s+do|jor|jor\s+do|bahaal|bahal|chalu|wapas|dobara)\b"
)
V3_IMP_NOUN = r"\b(?:degrad\w*|impair\w*|penalt\w*|noise|osnr|snr|signal|quality|kharabi|shor|nuqs)\b"
V3_CLEAR_VERB = (
    r"\b(?:clear|remove|khatam|hatao|hata|restore|normal|normalize|undo|wapas|recover|"
    r"reset|revert|theek|thik|durust|sahi|heal|fix|repair|wipe|erase|delete|eliminate|mita|mitao|saaf|door|no\s+longer|lift|cancel|strip\w*)\b|"
    r"\b(?:take|get|pull)\s+(?:\S+\s+){0,5}(?:off|away)\b|\bpehle\s+jais[aie]\b"
)
# v6: "remove the 10 dB penalty" takes a penalty off although it names a dB value.
V6_TAKE_OFF = (
    r"\b(?:drop\s+(?:the\s+)?(?:penalty|noise|impairment|degradation)|remove|clear|lift|cancel|undo|strip\w*|wipe|erase|delete|eliminate|hata\w*|khatam|mita\w*|door|"
    r"(?:take|get|pull)\s+(?:\S+\s+){0,6}(?:off|away))\b"
)
V6_MAKE_WORSE = (
    r"\b(?:degrade|impair|inject|apply|add|reduce|lower|worsen|decrease|introduce|put|gira\w*|laga|lagao|"
    r"daal\w*|dalo|kam|kami|kamzor|ghata\w*|barha\w*|neeche|niche|by|knock|set|give)\b"
)
V3_CLEAR_STRONG = r"\b(?:theek|thik|durust)\s+(?:kar|ho)\w*|\bnormal\s+kar\w*|\bpehle\s+jais[aie]\b|\bnormali[sz]e\b"
V3_DEGRADE_VERB = (
    r"\b(?:degrade|impair|inject|apply|add|reduce|lower|kharab|worsen|decrease|introduce|put|"
    r"gira|girao|gira\s+do|laga|lagao|laga\s+do|daal\w*|dalo|kam|neeche|niche|bigaa?d\w*|bigaa?r\w*|needs?|hit|simulate|kami|kamzor|ghata\w*|barha\w*|set|give|knock|bump|increase|raise|weaken)\b|\bpenalt\w*\b|"
    r"\bby\s+\d+(?:\.\d+)?\s*db\b"
)
# Question markers that make a command a question (read-only).
V3_QUESTION = (
    r"^\s*(?:is|are|does|do|did|has|have|had|was|were|who|whose|when|where|why|which|what|how|predict|expected?|explain|describe|"
    r"will|would|could|can|should|shall|may|might|if|suppose|"
    r"assuming|imagine|agar)\b|"
    r"\b(?:tarika|tareeka|tareeqa|tariqa|kya|kaya|kyun|kyon|kitna|kitni|kitne|konsa|"
    r"kaunsa|kaun|kon|kaunse|konse|konsi|kaunsi|konsa|hoga|hogi|honge|padega|padegi|agar|suppose|hypothetical\w*|possible|posible|feasible|asar|kis|"
    r"sakta|sakti|sakte|skta|skti|skte|saktay)\b|"
    # negations: "don't remove LP-2", "LP-5 ko mat hatao"
    r"\b(?:dont|do\s+not|must\s+not|should\s+not|shouldnt|mustnt|never|mat|mt)\b|"
    r"\b(?:under|in)\s+no\s+(?:circumstances?|case|event)\b|\bon\s+no\s+account\b|\bby\s+no\s+means\b|"
    r"\b(?:nahi|nahin|na)\s+(?:kar|karo|karna|karein|karen|hatana|hatao|kaatna|jodna|todna)\b|"
    # planning only: "dry run", "simulate only", "estimate impact", "compare"
    r"\b(?:dry\s*run|simulat\w+\s+only|only\s+simulat\w+|just\s+simulat\w+|(?:do\s+not|without)\s+apply\w*|confirm|verify|estimate|impact|effect|compare|preview|plan)\b|"
    # indirect questions: "I want to know if ...", "wondering whether ..."
    r"\bknow\s+(?:if|whether)\b|\bwonder\w*|\bwhether\b|\bcurious\b|"
    # v6: waiting and leaving things alone
    r"^\s*(?:wait|leave|avoid|keep|hold)\b|\bhold\s+off\b|\brehne\s+d\w+|\bbaghair\b|\bse\s+pehle\b"
)


def normalize_host_name(value):
    """v3: only "h12", "host 12" or a bare number are hosts. ROADMs (r1),
    transponders (tp1) and lightpaths (LP-001) are rejected (None)."""
    value = str(value or "").lower().strip()
    match = re.fullmatch(r"(?:h|host)?\s*[\-_]?\s*(\d+)", value)
    if match:
        return f"h{int(match.group(1))}"
    return None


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
        # v3: "lightpath 4", "lightpath number 4", "lightpath #4"
        match = re.search(
            r"\blight\s*path\s*(?:numbered|number|no\.?|num|#)?\s*[\-_]?(\d+)\b",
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
            "cable"
        ]
    ):
        # v3: numbers of hosts, transponders and lightpaths are not ROADMs
        # ("disconnect host 6 and host 14" is not a fiber cut r6-r14).
        cleaned = re.sub(
            r"\b(?:lp|host|h|tp|transponder|light\s*path(?:\s*(?:number|no\.?|#))?)[\s\-_]*\d+\b",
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

    # v5: no hidden default. Without a dB value the command is incomplete.
    return None


# ──────────────────────────────────────────────
# Strict Read-Only Inquiry Guard
# ──────────────────────────────────────────────

def is_question_or_inquiry(text, strong_only=False):
    """
    Questions and inquiries must never modify the dataplane.
    """
    text = v3_normalize(str(text or "").strip())

    if not text:
        return True

    if "?" in text:
        return True

    # v3: question words anywhere (kya, tarika, sakta, possible) or a question
    # opening (is / can / should / if / agar ...).
    if _has(V3_QUESTION, text):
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

    # v3: whole words only ("what" must not match "whatever").
    has_inquiry = any(
        re.search(r"\b" + re.escape(word) + r"(?:s|ing|ed)?\b", text)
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
#   llm_llama   LLM only, llama3.1:8b (v3; was llama3.2:1b), no rules
#   llm_qwen7   LLM only, qwen2.5:7b (v4), no rules
PARSER_MODES = ("hybrid", "rules", "llm_qwen", "llm_llama", "llm_qwen7")
PARSER_MODE = os.environ.get("SDON_PARSER_MODE", "hybrid")
if PARSER_MODE not in PARSER_MODES:
    PARSER_MODE = "hybrid"
from llm_client import PRIMARY_MODEL as _PM, FALLBACK_MODEL as _FM, QWEN_LARGE_MODEL as _QL
LLM_ONLY_MODELS = {"llm_qwen": _PM, "llm_llama": _FM, "llm_qwen7": _QL}

ROADM_RE = re.compile(r"^r\d+$")


def _sort_targets(llm_result):
    """v6: sorts the model's "targets" list by device type, keeping the order."""
    found = {"host": [], "roadm": [], "tp": [], "lp": []}
    targets = llm_result.get("targets") or []
    if isinstance(targets, str):
        targets = [targets]
    for kind, number in re.findall(
        r"(?<![a-z])(lightpath|lp|transponder|tp|roadm|r|host|h)[\s\-_]*(\d+)",
        " ".join(str(t) for t in targets).lower()
    ):
        number = int(number)
        kind, name = {
            "lightpath": ("lp", f"LP-{number:03d}"), "lp": ("lp", f"LP-{number:03d}"),
            "transponder": ("tp", f"tp{number}"), "tp": ("tp", f"tp{number}"),
            "roadm": ("roadm", f"r{number}"), "r": ("roadm", f"r{number}"),
            "host": ("host", f"h{number}"), "h": ("host", f"h{number}"),
        }[kind]
        if name not in found[kind]:
            found[kind].append(name)
    return found


def _llm_intent_is_grounded(intent, text):
    """v5.1: every device, lightpath and dB value of a network change must be
    written in the text. A model may never fill in a target the operator did
    not name. The check can only block a change, never create or correct one."""
    if intent.get("action") in ("VIEW", "TELEMETRY_QUERY"):
        return True
    said = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", str(text or ""))}
    said |= {float(n) for n in re.findall(r"\d+", str(text or ""))}
    for key in ("src", "dst", "id", "target", "r1", "r2", "penalty_db"):
        value = intent.get(key)
        if value is None:
            continue
        number = re.search(r"\d+(?:\.\d+)?", str(value))
        if not number or float(number.group(0)) not in said:
            return False
    return True


def map_llm_only(llm_result, text):
    """LLM output -> intent, or a read-only VIEW if a target is missing or was
    not named in the text. Used the same way for every model."""
    intent = _map_llm_fields(llm_result, text)
    if _llm_intent_is_grounded(intent, text):
        return intent
    return {"action": "VIEW", "text": text}


def _map_llm_fields(llm_result, text):
    """Turn the LLM output into an intent with no rule help.

    v6: the action follows from the verb family the model chose (intent_type),
    the object it named and the TYPE of the targets. Two ROADMs are always a
    fiber, a lightpath id with a SIGNAL object is always an impairment. If the
    targets do not fit the action, nothing is changed (VIEW)."""
    view = {"action": "VIEW", "text": text}
    if (
        not str(llm_result.get("_source", "")).startswith("LLM")
        or "error" in llm_result
    ):
        return view

    intent_type = str(llm_result.get("intent_type") or "").upper()
    request_type = str(llm_result.get("request_type") or "").upper()
    obj = str(llm_result.get("object") or "").upper()
    found = _sort_targets(llm_result)
    hosts, roadms, tps, lps = (found[k] for k in ("host", "roadm", "tp", "lp"))

    if intent_type == "TELEMETRY":
        return {"action": "TELEMETRY_QUERY", "roadm": roadms[0] if roadms else None,
                "lp_id": lps[0] if lps else None, "text": text}

    # v4: anything but a COMMAND is read-only, whatever intent it names.
    if request_type != "COMMAND":
        return view

    span = len(roadms) == 2 and not (hosts or tps or lps)
    one_lp = len(lps) == 1 and not (hosts or roadms or tps)

    # The same verb means different actions on different objects: "disconnect"
    # or "remove" a fiber is a cut, "join" a fiber is a repair, "remove" or
    # "fix" the noise of a lightpath is clearing its impairment.
    if intent_type == "REMOVE" and span and obj == "FIBER":
        intent_type = "CUT_FIBER"
    elif intent_type == "PROVISION" and span and obj == "FIBER":
        intent_type = "REPAIR_FIBER"
    elif intent_type in ("REMOVE", "REPAIR_FIBER") and one_lp and obj == "SIGNAL":
        intent_type = "CLEAR_DEGRADATION"

    if intent_type in ("CUT_FIBER", "REPAIR_FIBER"):
        return {"action": intent_type, "r1": roadms[0], "r2": roadms[1]} if span else view

    if intent_type == "DEGRADE":
        try:
            penalty = abs(float(llm_result.get("penalty_db")))
        except (TypeError, ValueError):
            penalty = 0.0
        if one_lp and penalty:  # v5: no hidden default penalty
            return {"action": "DEGRADE_LIGHTPATH", "id": lps[0], "penalty_db": penalty}
        return view

    if intent_type == "CLEAR_DEGRADATION":
        return {"action": "CLEAR_DEGRADATION", "id": lps[0]} if one_lp else view

    if intent_type == "PROVISION":
        if len(hosts) == 2:
            return {"action": "PROVISION", "src": hosts[0], "dst": hosts[1],
                    "sla": normalize_sla(llm_result.get("sla") or "SILVER")}
        return view

    if intent_type == "REMOVE":
        if len(lps) == 1:
            return {"action": "REMOVE_BY_ID", "id": lps[0]}
        if lps:
            return view
        if len(tps) == 1:
            return {"action": "REMOVE_BY_TP", "target": tps[0]}
        if len(hosts) == 2:
            return {"action": "REMOVE_BY_HOSTS", "src": hosts[0], "dst": hosts[1]}
        if len(roadms) == 1 and not hosts and not tps:
            return {"action": "REMOVE_BY_ROADM", "target": roadms[0]}

    return view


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
        "attempts": result.get("_attempts"),
        "call_errors": result.get("_call_errors") or [],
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
    # v3: all rules see the typo-corrected text; the LLM sees the original text.
    text_lower = v3_normalize(text)
    text_clean = text_lower

    # FIX: match whole words only. Substring matching made "ber" match
    # "fiber" and "number", so "Sever fiber between r1 and r4" was routed
    # to TELEMETRY_QUERY instead of CUT_FIBER.
    osnr_inquiry = bool(re.search(
        r"\b(?:osnr|snr|ber|power|telemetry|loss)\b",
        text_clean
    ))
    target_roadm = extract_roadm_target(text_clean)
    target_lp = extract_lp_id(text_clean)

    # v2/v3: a command that changes OSNR (degrade / clear) is not a telemetry query
    impairment_cmd = _has(V3_CLEAR_VERB, text_clean) or _has(V3_DEGRADE_VERB, text_clean) \
        or _has(r"\b(?:noise|apply|kharab|undo)\b", text_clean)
    # v3: "simulate loss of the r1-r2 fiber" is a fiber command, not telemetry
    _r1, _r2 = extract_roadm_pair(text_clean)
    fiber_cmd = bool(_r1 and _r2 and (_has(V3_CUT, text_clean) or _has(V3_REPAIR, text_clean)))
    if osnr_inquiry and (target_roadm or target_lp) and not impairment_cmd and not fiber_cmd:
        return {
            "action": "TELEMETRY_QUERY",
            "roadm": target_roadm,
            "lp_id": target_lp,
            "text": text
        }

    # v2/v3: impairment commands are decided before fiber and removal rules, so
    # that "LP-005 ki degradation khatam karo" clears the impairment instead of
    # removing the lightpath.
    v2_lp = extract_lp_id(text_lower)
    if v2_lp and not is_question_or_inquiry(text_lower, strong_only=True):
        has_imp_noun = _has(V3_IMP_NOUN, text_lower)
        has_clear_verb = _has(V3_CLEAR_VERB, text_lower)
        has_degrade_verb = _has(V3_DEGRADE_VERB, text_lower)
        has_amount = _has(r"\d+(?:\.\d+)?\s*db\b", text_lower)
        if has_imp_noun and _has(V6_TAKE_OFF, text_lower) and not _has(V6_MAKE_WORSE, text_lower):
            return {"action": "CLEAR_DEGRADATION", "id": v2_lp}
        if (has_imp_noun and has_clear_verb and not has_amount) or _has(V3_CLEAR_STRONG, text_lower):
            return {"action": "CLEAR_DEGRADATION", "id": v2_lp}
        if (has_imp_noun or has_amount) and has_degrade_verb:
            penalty = extract_osnr_penalty(text_lower)
            if penalty is None:  # v5: ask instead of assuming 30 dB
                return {"action": "VIEW", "text": text}
            return {"action": "DEGRADE_LIGHTPATH", "id": v2_lp,
                    "penalty_db": penalty}

        # v6: "OSNR" alone makes a text look like a read request. If a command verb
        # is there too and no rule above fits, the model decides (hybrid only).
        without_noun = re.sub(r"\b(?:osnr|snr)\b", " ", text_lower)
        if osnr_inquiry and impairment_cmd and not is_question_or_inquiry(without_noun):
            return map_llm_only(_traced_llm(text), text)

    # Questions, hypotheticals and read requests never change the network.
    if is_question_or_inquiry(text_lower):
        return {
            "action": "VIEW",
            "text": text
        }

    src, dst = extract_host_pair_from_text(text_lower)
    roadm_target = extract_roadm_target(text_lower)
    roadm_1, roadm_2 = extract_roadm_pair(text_lower)
    lp_id = extract_lp_id(text_lower)
    sla = extract_sla(text_lower)

    # Fiber repair and cut need two ROADMs. Repair is checked first so that
    # "bring the r1-r2 fiber back up" is not read as a cut.
    if roadm_1 and roadm_2 and roadm_1 != roadm_2:
        if _has(V3_REPAIR, text_lower):
            return {"action": "REPAIR_FIBER", "r1": roadm_1, "r2": roadm_2}
        if _has(V3_CUT, text_lower):
            return {"action": "CUT_FIBER", "r1": roadm_1, "r2": roadm_2}

    has_provision = _has(V3_PROVISION, re.sub(r"\bnahi\s+chahiye\b", " ", text_lower))
    has_remove = _has(V3_REMOVE, text_lower)

    # v3: two hosts and an explicit SLA class ("h21 to h5 gold please") is a
    # provisioning request even without a verb.
    if src and dst and not has_remove and _has(r"\b(?:gold|silver|bronze)\b", text_lower):
        has_provision = True

    if has_provision and src and dst and not has_remove:
        return {
            "action": "PROVISION",
            "src": src,
            "dst": dst,
            "sla": sla
        }

    if has_remove and not has_provision:
        if lp_id:
            return {"action": "REMOVE_BY_ID", "id": lp_id}

        tp_match = re.search(r"\b(?:tp|transponder)\s*[\-_]?(\d+)\b", text_lower)
        # v6: two ROADMs name a fiber, never "all lightpaths on a ROADM"
        if roadm_target and not tp_match and not (roadm_1 and roadm_2):
            return {"action": "REMOVE_BY_ROADM", "target": roadm_target}
        if tp_match:
            return {"action": "REMOVE_BY_TP", "target": f"tp{int(tp_match.group(1))}"}

        if src and dst:
            return {"action": "REMOVE_BY_HOSTS", "src": src, "dst": dst}

    read_only_words = [
        "show", "list", "display", "summary", "status", "details", "detail",
        "info", "alarm", "spectrum", "wavelength", "frequency", "osnr", "ber",
        "latency"
    ]
    if any(
        re.search(r"\b" + re.escape(word) + r"\b", text_lower)
        for word in read_only_words
    ):
        return {"action": "VIEW", "text": text}

    # v3: the LLM output goes through the same strict, typed mapping as the
    # LLM-only modes. v2 filled missing LLM fields from the rule parser and
    # treated any "target" as a ROADM, which turned some fiber cuts into
    # "remove all lightpaths on a ROADM".
    try:
        llm_result = _traced_llm(text)
        return map_llm_only(llm_result, text)
    except Exception as error:
        print(f"[LLM Exception]: {error}")

    return {"action": "VIEW", "text": text}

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