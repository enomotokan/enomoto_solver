"""作業表: 同じ並びのまま静的 (st) と動的 (dy) を続けて回す。jobs_a = P58・240 問の側 (misc07 は種 1〜3)、jobs_b = collection の側"""
import json
sh = lambda P, S: [[p, s, 60, t, {"THREADS": 1, "ENOMOTO_MIP_ORBPP": v}] for s in S for i, p in enumerate(P) for t, v in ((("st", "static"), ("dy", "dyn"))[::1 if (i + s) % 2 else -1])]
q3 = lambda b: [b + q for q in ("", "__q1", "__q2")]
M = ["misc07"] + [f"misc07__q{k}" for k in range(1, 7)]
json.dump(sh(M, (1, 2, 3)) + sh(q3("neos-911970") + q3("supportcase18") + q3("graph20-20-1rand"), (1,)) + sh(q3("neos-911970"), (2, 3)) + sh(["physiciansched3-3", "neos-4722843-widden"], (1,)), open("jobs_a.json", "w"))
C = "neos-5182409-nasivi neos-3209519-ruhr neos-1599274 brazil3 neos-5260764-orauea ab71-20-100 ab51-40-100 ab67-40-100 neos-3075395-nile neos-1593097 neos-4359986-taipa neos-4391920-timok supportcase37 physiciansched3-4".split()
cond = set()
for l in open("count_coll.jsonl"):
    r = json.loads(l)
    if any("ORBPP cond" in x for x in r["lines"]): cond.add(r["p"])
json.dump(sh([p for b in C for p in q3(b) if p in cond], (1,)), open("jobs_b.json", "w"))
