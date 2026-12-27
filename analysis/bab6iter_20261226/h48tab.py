"""消せる行のある 48 問の根の LP: python3 h48tab.py h48.jsonl h48_same.txt。LP の値 (最小化) が 1e-6 (相対) より動いた問題を強い・弱いに分ける。"""
import json, math, sys
R = {json.loads(l)["lp"]: json.loads(l) for l in open(sys.argv[1])}; same = dict(l.split() for l in open(sys.argv[2])); P = sorted({k.split("@")[0] for k in same}); c = dict(同じLP=[], 同じ値=[], 強い=[], 弱い=[], 不明=[]); L = []
for p in P:
    a, b = same.get(p + "@def"), same.get(p + "@rdc")
    if a is None or b is None: c["不明"].append(p); continue
    if a == b: c["同じLP"].append(p); continue
    x, y = R.get(a, {}), R.get(b, {})
    if x.get("status") != "Optimal" or y.get("status") != "Optimal": c["不明"].append((p, x.get("status"), y.get("status"))); continue
    d = (y["obj"] - x["obj"]) / max(1, abs(x["obj"])); L.append(math.log(max(1, y["iters"]) / max(1, x["iters"])))
    c["同じ値" if abs(d) <= 1e-6 else "強い" if d > 0 else "弱い"].append((p, "%.8g→%.8g" % (x["obj"], y["obj"]), "%d→%d" % (x["iters"], y["iters"])))
print("LP の書き出しが出た問題", len(P)); [print(k, len(v), v) for k, v in c.items()]; print("反復の比 (LP が違う %d 問、HiGHS 種 0): %.3f" % (len(L), math.exp(sum(L) / len(L))))
