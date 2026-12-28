"""res_ab17.jsonl の集計: 問題・種ごとに off/cap の秒・解・下界と、待ちの上限に着いたか・余分の待ち。python3 absum.py res_ab17.jsonl"""
import json, math, re, sys
R = {}
for l in open(sys.argv[1]): r = json.loads(l); R[r["p"], r["s"], r["arm"]] = r
lr = []; both = []
def ex(r):
    n = " ".join(r["notes"]); j = re.search(r"joined ([0-9.]+)s after", n); return ("cap着 " + j[1]) if j else "-"
for (p, s, a) in sorted(R):
    if a != "off" or (p, s, "cap") not in R: continue
    o, c = R[p, s, "off"], R[p, s, "cap"]; O, C = o["result"], c["result"]; so, sc = "optimal" == O["status"], "optimal" == C["status"]
    print(f"{p:22} {s} | {O['time'] if so else 999:7.1f} {C['time'] if sc else 999:7.1f} | {O['objective']} {C['objective']} | {O['bound']:.6g} {C['bound']:.6g} | {ex(o)} / {ex(c)}")
    if so or sc: lr.append((p, s, math.log((min(C["time"], 120) + 1) / (min(O["time"], 120) + 1)))); both.append((so, sc))
if lr: m = sum(x[2] for x in lr) / len(lr); print("組", len(lr), "解けた 切/入", sum(a for a, _ in both), sum(b for _, b in both), "時間の比 (sgm 1 秒)", round(math.exp(m), 3), "大きい差", [(p, s, round(math.exp(v), 2)) for p, s, v in lr if abs(v) > .2])
