"""python3 tab_p.py res_p.jsonl: ARMS の腕 (def 既定・not t なし・p 最初の形・p2 直した形)を問題・種ごとに並べ、(秒 + 10) の幾何平均の比 (÷ 既定) を問題ごとと全体で出す。時間切れは制限時間で数える"""
import json, math, os, sys
ARMS = os.environ.get("ARMS", "def,not,p2").split(",")  # 先頭が比の基準
d = {}; obj = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); q = r["result"]; a = r["tag"].split("_")[1]
        if not r["tag"].startswith("pp_"): continue
        T = "time" in str(q["status"])
        d.setdefault((r["threads"], r["problem"]), {}).setdefault(r["seed"], {})[a] = (r["tl"] if T else q["time"], q.get("nodes"), T)
        if q["status"] == "optimal": obj.setdefault(r["problem"], []).append(q["objective"])
gm = lambda x: math.exp(sum(x) / len(x))
tot = {}
for (th, p), v in sorted(d.items()):
    v = {s: x for s, x in sorted(v.items()) if all(a in x for a in ARMS)}
    if not v: continue
    c = []
    for a in ARMS:
        lr = [math.log((x[a][0] + 10) / (x[ARMS[0]][0] + 10)) for x in v.values()]
        tot.setdefault((th, a), []).append(sum(lr) / len(lr))
        c.append("/".join(f"{x[a][0]:.0f}{'*' if x[a][2] else ''}" for x in v.values()) + (f" ({gm(lr):.3f})" if a != ARMS[0] else ""))
    print(f"| {p} {th}T | " + " | ".join(c) + " |")
for k, v in sorted(tot.items()): print(k, "問題ごとにならした比", round(gm(v), 3), "問題数", len(v))
for p, v in obj.items():
    if max(v) - min(v) > 1e-6 * max(1, abs(v[0])): print("目的値の食い違い", p, min(v), max(v))
