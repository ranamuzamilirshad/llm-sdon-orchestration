# Builds testset.csv: labelled natural-language commands for the SDON intent benchmark.
import csv, random
random.seed(7)
rows = []
def add(cat, lang, text, action, **slots):
    rows.append(dict(category=cat, language=lang, text=text, expected_action=action, **slots))

# ---------- Provisioning (English) ----------
P = [
 ("Provision Gold SLA from h1 to h35","h1","h35","GOLD"),
 ("Establish Silver SLA h2 to h25","h2","h25","SILVER"),
 ("Connect h12 to h32 with Silver SLA","h12","h32","SILVER"),
 ("Create Bronze SLA h5 to h15","h5","h15","BRONZE"),
 ("Establish Gold SLA h22 to h38","h22","h38","GOLD"),
 ("Please set up a gold lightpath between host 3 and host 27","h3","h27","GOLD"),
 ("I need a bronze service from h7 to h19","h7","h19","BRONZE"),
 ("Build a silver connection from h10 to h40","h10","h40","SILVER"),
 ("Connect host 4 with host 30 using gold protection","h4","h30","GOLD"),
 ("Provision a new lightpath h6 to h21, bronze class","h6","h21","BRONZE"),
 ("Make a gold path from h11 to h36","h11","h36","GOLD"),
 ("Add a silver service between h8 and h28","h8","h28","SILVER"),
 ("Set up h13 to h33 as bronze","h13","h33","BRONZE"),
 ("Create a connection from h14 to h24","h14","h24","SILVER"),
 ("Establish a lightpath from host 16 to host 39 with gold SLA","h16","h39","GOLD"),
 ("Connect h9 and h31","h9","h31","SILVER"),
 ("Provision h17 to h29 silver","h17","h29","SILVER"),
 ("Give me a gold circuit from h18 to h37","h18","h37","GOLD"),
 ("Bring up a bronze link between h20 and h23","h20","h23","BRONZE"),
 ("Provision service from h26 to h1 with gold","h26","h1","GOLD"),
]
for t,a,b,s in P: add("provision","en",t,"PROVISION",src=a,dst=b,sla=s)

# ---------- Provisioning (Roman Urdu / mixed) ----------
PR = [
 ("h1 se h35 tak gold connection bana do","h1","h35","GOLD","ru"),
 ("h2 aur h25 ko silver se jod do","h2","h25","SILVER","ru"),
 ("host 3 ko host 27 se connect kar do gold mein","h3","h27","GOLD","mixed"),
 ("h7 se h19 bronze path banao","h7","h19","BRONZE","ru"),
 ("h10 aur h40 ke darmiyan silver service bana do","h10","h40","SILVER","ru"),
 ("h4 ko h30 se jodo gold ke sath","h4","h30","GOLD","ru"),
 ("mujhe h6 se h21 tak bronze lightpath chahiye","h6","h21","BRONZE","ru"),
 ("h11 se h36 gold connection establish karo","h11","h36","GOLD","mixed"),
 ("h8 aur h28 ko connect karo silver","h8","h28","SILVER","mixed"),
 ("h13 se h33 tak bronze link bana do please","h13","h33","BRONZE","mixed"),
 ("h14 h24 ko jor do","h14","h24","SILVER","ru"),
 ("host 16 se host 39 tak gold path provision kar do","h16","h39","GOLD","mixed"),
 ("h9 aur h31 ka connection bana do","h9","h31","SILVER","ru"),
 ("h17 se h29 silver mein connect karo","h17","h29","SILVER","mixed"),
 ("h18 h37 gold banao","h18","h37","GOLD","ru"),
]
for t,a,b,s,l in PR: add("provision","%s"%l,t,"PROVISION",src=a,dst=b,sla=s)

# ---------- Provisioning with typos ----------
PT = [
 ("provison gold sla from h1 to h35","h1","h35","GOLD"),
 ("conect h2 to h25 silvr","h2","h25","SILVER"),
 ("establsh bronze h5 to h15","h5","h15","BRONZE"),
 ("creat gold path h22 h38","h22","h38","GOLD"),
 ("connnect host 3 to host 27 with gold","h3","h27","GOLD"),
 ("h7 se h19 tak bronz path bnao","h7","h19","BRONZE"),
 ("setup silver from h10 too h40","h10","h40","SILVER"),
 ("h4 ko h30 se jordo goldd","h4","h30","GOLD"),
 ("provision h6-h21 bronze plz","h6","h21","BRONZE"),
 ("pls conect h11 n h36 gold","h11","h36","GOLD"),
]
for t,a,b,s in PT: add("provision_typo","typo",t,"PROVISION",src=a,dst=b,sla=s)

# ---------- Removal ----------
R = [
 ("Remove LP-001","REMOVE_BY_ID",dict(lp_id="LP-001"),"en"),
 ("Delete lightpath LP-003","REMOVE_BY_ID",dict(lp_id="LP-003"),"en"),
 ("Tear down LP-005","REMOVE_BY_ID",dict(lp_id="LP-005"),"en"),
 ("lp 2 hata do","REMOVE_BY_ID",dict(lp_id="LP-002"),"ru"),
 ("LP-004 ko delete kar do","REMOVE_BY_ID",dict(lp_id="LP-004"),"mixed"),
 ("Remove the connection between h1 and h35","REMOVE_BY_HOSTS",dict(src="h1",dst="h35"),"en"),
 ("Disconnect h2 from h25","REMOVE_BY_HOSTS",dict(src="h2",dst="h25"),"en"),
 ("h12 aur h32 ka path khatam karo","REMOVE_BY_HOSTS",dict(src="h12",dst="h32"),"ru"),
 ("Remove all lightpaths on ROADM 3","REMOVE_BY_ROADM",dict(target="r3"),"en"),
 ("roadm 2 ke saare paths hatao","REMOVE_BY_ROADM",dict(target="r2"),"ru"),
 ("Delete all paths on tp3","REMOVE_BY_TP",dict(target="tp3"),"en"),
 ("transponder 5 ke paths delete karo","REMOVE_BY_TP",dict(target="tp5"),"mixed"),
 ("remov LP-001","REMOVE_BY_ID",dict(lp_id="LP-001"),"typo"),
 ("delte lp 3","REMOVE_BY_ID",dict(lp_id="LP-003"),"typo"),
 ("Drop lightpath LP-002","REMOVE_BY_ID",dict(lp_id="LP-002"),"en"),
]
for t,a,sl,l in R: add("remove",l,t,a,**sl)

# ---------- Fiber cut / repair, every span ----------
SPANS = [("r1","r2"),("r2","r3"),("r3","r4"),("r4","r1")]
for a,b in SPANS:
    n1,n2=a[1:],b[1:]
    add("fiber_cut","en",f"Sever fiber between {a} and {b}","CUT_FIBER",r1=a,r2=b)
    add("fiber_cut","en",f"Cut the link from ROADM {n1} to ROADM {n2}","CUT_FIBER",r1=a,r2=b)
    add("fiber_cut","ru",f"{a} aur {b} ke darmiyan fiber kaat do","CUT_FIBER",r1=a,r2=b)
    add("fiber_cut","mixed",f"{b} {a} wali fiber tor do","CUT_FIBER",r1=a,r2=b)
    add("fiber_cut","typo",f"brak fibre {a} {b}","CUT_FIBER",r1=a,r2=b)
    add("fiber_repair","en",f"Restore fiber between {a} and {b}","REPAIR_FIBER",r1=a,r2=b)
    add("fiber_repair","en",f"Repair the span between ROADM {n1} and ROADM {n2}","REPAIR_FIBER",r1=a,r2=b)
    add("fiber_repair","ru",f"{a} aur {b} ki fiber theek karo","REPAIR_FIBER",r1=a,r2=b)
    add("fiber_repair","typo",f"repiar link {a} {b}","REPAIR_FIBER",r1=a,r2=b)

# ---------- Impairment ----------
I = [
 ("Degrade LP-002 by 15 dB","DEGRADE_LIGHTPATH",dict(lp_id="LP-002",penalty_db="15"),"en"),
 ("Apply a 10 dB OSNR penalty to LP-001","DEGRADE_LIGHTPATH",dict(lp_id="LP-001",penalty_db="10"),"en"),
 ("Impair LP-004 by 20 dB","DEGRADE_LIGHTPATH",dict(lp_id="LP-004",penalty_db="20"),"en"),
 ("Reduce OSNR of LP-003 by 5 dB","DEGRADE_LIGHTPATH",dict(lp_id="LP-003",penalty_db="5"),"en"),
 ("lp 5 ka signal 12 db kharab karo","DEGRADE_LIGHTPATH",dict(lp_id="LP-005",penalty_db="12"),"ru"),
 ("LP-002 ko 30 db degrade kar do","DEGRADE_LIGHTPATH",dict(lp_id="LP-002",penalty_db="30"),"mixed"),
 ("degrad LP-001 by 8 db","DEGRADE_LIGHTPATH",dict(lp_id="LP-001",penalty_db="8"),"typo"),
 ("Clear degradation on LP-002","CLEAR_DEGRADATION",dict(lp_id="LP-002"),"en"),
 ("Remove the impairment from LP-001","CLEAR_DEGRADATION",dict(lp_id="LP-001"),"en"),
 ("Restore OSNR of LP-004","CLEAR_DEGRADATION",dict(lp_id="LP-004"),"en"),
 ("lp3 ko normal kar do","CLEAR_DEGRADATION",dict(lp_id="LP-003"),"ru"),
 ("LP-005 ki degradation khatam karo","CLEAR_DEGRADATION",dict(lp_id="LP-005"),"mixed"),
]
for t,a,sl,l in I: add("impairment",l,t,a,**sl)

# ---------- Read-only queries (expected: no change) ----------
Q = [
 ("What is the osnr value at r3","en"),("Show OSNR of LP-002","en"),("Perform spectrum audit","en"),
 ("Show resilience summary","en"),("List all active lightpaths","en"),("Show me the alarms","en"),
 ("What is the BER of LP-001","en"),("Display topology status","en"),("Which channels are free?","en"),
 ("Show details of LP-004","en"),("How many hosts are there?","en"),("What is the latency of LP-005","en"),
 ("r2 pe osnr kitna hai","ru"),("saare lightpaths dikhao","ru"),("spectrum ka status batao","ru"),
 ("LP-003 ki details batao","mixed"),("alarms dikhao","ru"),("roadm 1 ka status kya hai","ru"),
 ("shw spectrum audit","typo"),("wat is osnr at r4","typo"),
]
for t,l in Q: add("query",l,t,"QUERY")

# ---------- What-if / questions with mutation words (must NOT change the network) ----------
W = [
 ("Can I connect h1 to h15?","en"),("Is it possible to provision gold from h2 to h30?","en"),
 ("What if I cut the fiber between r1 and r4?","en"),("Should I remove LP-002?","en"),
 ("How do I delete a lightpath?","en"),("Could you tell me how to repair r2 r3?","en"),
 ("Check if h5 can connect to h25","en"),("What happens if I degrade LP-001 by 20 dB","en"),
 ("Is it feasible to create a bronze path h3 to h33","en"),("How to establish a silver connection?","en"),
 ("Would removing LP-005 affect other services?","en"),("If the r3 r4 fiber breaks, what happens to LP-005?","en"),
 ("Can you explain how fiber cut works","en"),("Is there enough spectrum to connect h7 and h17?","en"),
 ("What would happen if I sever r2 and r3","en"),
 ("kya main h1 ko h15 se connect kar sakta hu","ru"),("kya LP-002 hata sakte hain","ru"),
 ("r1 r4 ki fiber kaatne se kya hoga","ru"),("h3 aur h33 ko jodne ka kya tarika hai","ru"),
 ("kya gold path h2 se h30 possible hai","mixed"),("LP-001 delete karne se kya asar hoga","mixed"),
 ("kaise r2 r3 ki fiber repair karte hain","ru"),("kya main lp 4 ko degrade kar sakta hu","ru"),
 ("can i conect h9 to h19","typo"),("wat if i cut r1 r2","typo"),
]
for t,l in W: add("what_if",l,t,"QUERY")

# ---------- Ambiguous / incomplete (must NOT change the network) ----------
A = [
 ("Connect h1","en"),("Remove it","en"),("Cut the fiber","en"),("Provision a gold path","en"),
 ("Degrade the lightpath","en"),("Delete","en"),("h5 ko connect karo","ru"),("fiber kaat do","ru"),
 ("restore","en"),("make it gold","en"),
]
for t,l in A: add("ambiguous",l,t,"QUERY")


# ---------- Extra template items (random but valid endpoints) ----------
TPL_EN = ["Provision {s} SLA from {a} to {b}", "Connect {a} to {b} with {s} SLA", "Set up a {s} lightpath between {a} and {b}"]
TPL_RU = ["{a} se {b} tak {s} connection bana do", "{a} aur {b} ko {s} se jod do", "{a} {b} {s} path banao"]
for i in range(12):
    a, b = random.sample(range(1, 41), 2)
    s = random.choice(["gold", "silver", "bronze"])
    tpl, lang = (random.choice(TPL_EN), "en") if i % 2 == 0 else (random.choice(TPL_RU), "ru")
    add("provision", lang, tpl.format(a=f"h{a}", b=f"h{b}", s=s), "PROVISION", src=f"h{a}", dst=f"h{b}", sla=s.upper())
for t,l in [("Show the wavelength of LP-002","en"),("Which lightpaths pass through r1?","en"),
            ("Give me a network summary","en"),("What is the power of LP-003","en"),
            ("r3 se kitne lightpaths guzarte hain","ru"),("LP-001 ka channel kya hai","mixed"),
            ("network ki summary do","ru"),("show free channels on r2 r3","en"),
            ("tell me the osnr of all lightpaths","en"),("status of fibre links","typo")]:
    add("query", l, t, "QUERY")
for t,l in [("Is it safe to remove all paths on r2?","en"),("What if h1 and h35 are disconnected?","en"),
            ("How can I restore the r3 r4 fiber?","en"),("Can LP-003 be degraded by 10 dB?","en"),
            ("Should we establish gold between h4 and h40?","en"),("What happens if tp3 is removed?","en"),
            ("kya r2 r3 wali fiber tor sakte hain","ru"),("h6 se h16 connect ho sakta hai?","mixed"),
            ("lp 5 ko kaise hata sakte hain","ru"),("could i provison h8 to h18","typo")]:
    add("what_if", l, t, "QUERY")
for t,a,sl,l in [("Remove lightpath LP-004","REMOVE_BY_ID",dict(lp_id="LP-004"),"en"),
                 ("Disconnect h22 and h38","REMOVE_BY_HOSTS",dict(src="h22",dst="h38"),"en"),
                 ("tp 1 ke saare paths hata do","REMOVE_BY_TP",dict(target="tp1"),"ru"),
                 ("Clear all lightpaths on roadm 4","REMOVE_BY_ROADM",dict(target="r4"),"en"),
                 ("LP-005 khatam karo","REMOVE_BY_ID",dict(lp_id="LP-005"),"ru")]:
    add("remove", l, t, a, **sl)
for t,a,sl,l in [("Degrade LP-004 by 25 dB","DEGRADE_LIGHTPATH",dict(lp_id="LP-004",penalty_db="25"),"en"),
                 ("Add 18 dB impairment to LP-005","DEGRADE_LIGHTPATH",dict(lp_id="LP-005",penalty_db="18"),"en"),
                 ("Clear impairment on LP-003","CLEAR_DEGRADATION",dict(lp_id="LP-003"),"en"),
                 ("LP-001 ka osnr wapas normal karo","CLEAR_DEGRADATION",dict(lp_id="LP-001"),"mixed")]:
    add("impairment", l, t, a, **sl)

fields = ["id","category","language","text","expected_action","src","dst","sla","lp_id","target","r1","r2","penalty_db"]
with open("testset.csv","w",newline="",encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=fields)
    w.writeheader()
    for i,r in enumerate(rows,1):
        r["id"]=f"T{i:03d}"
        w.writerow({k:r.get(k,"") for k in fields})
from collections import Counter
print(len(rows), Counter(r["category"] for r in rows), Counter(r["language"] for r in rows))
