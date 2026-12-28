"""`l` の働いた回数 (logs/ の「budget (HEURBUD)」の行) と、既定との一致を並べる。python3 sum_l.py (logs/ が要る)"""
import json, gzip, glob, re
from pathlib import Path
D = Path(__file__).resolve().parent
def fires(tag, p, s):
    return [l.strip() for l in gzip.open(D / "logs" / f"{tag}_{p}_s{s}.log.gz", "rt") if "HEURBUD" in l]
f = lambda x: "-" if x is None else f"{x:.6g}"
for name in ("res_t4l", "res_big_l"):
    print("##", name)
    for d in map(json.loads, open(D / f"{name}.jsonl")):
        r = d["result"]; F = fires(d["tag"], d["problem"], d["seed"])
        print(f"  {d['problem']:32} s{d['seed']} {r.get('status')} {r.get('time') or 0:.1f} {f(r.get('objective'))}/{f(r.get('bound'))} n{r.get('nodes')} 働き {len(F)}", F[:3])
R = {}
for d in map(json.loads, open(D / "res_p58l.jsonl")): R.setdefault((d["problem"], d["seed"]), {})[d["tag"]] = d["result"]
same = fin = tl = 0; bad = []; hit = []
for (p, s), v in sorted(R.items()):
    F = fires("p58_l", p, s)
    if F: hit.append((p, s, len(F), F[:2]))
    a, b = v["p58_def"], v["p58_l"]
    k = lambda r: (r["status"], r["nodes"], f(r["objective"]), f(r["bound"]))
    if k(a) == k(b): same += 1
    elif a["status"] == b["status"] == "time_limit": tl += 1; bad.append(("時間切れ", p, k(a), k(b), len(F)))
    else: bad.append(("差", p, k(a), k(b), a["time"], b["time"], len(F)))
print(f"## P58 {len(R)} 組: 同じ {same}、時間切れ同士で節点数などが違う {tl}、働いた {len(hit)}")
for x in hit + bad: print("  ", x)
