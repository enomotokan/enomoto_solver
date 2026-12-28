"""門 h の確認の集計。python3 sumc.py res_conf_t1.jsonl > sum_conf.txt (決めは README.md)"""
import gzip, json, math, random, re, sys
from pathlib import Path
L = Path(__file__).resolve().parents[1] / "removeC_20261224" / "logs"
ok = lambda r: r["result"]["status"].lower() == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
R = {(r["tag"][3:], r["problem"]): r for r in map(json.loads, open(sys.argv[1]))}
ps = json.load(open("problems_conf.json")); V = {"×1": [""], "q": [], "3 通り": [""]}
for v in sorted({q.partition("__")[2] for _, q in R} - {""}): V["q"].append("__" + v); V["3 通り"].append("__" + v)
def ratio(a, b, vs):
    g = {p: [math.log((sec(R[a, p + v]) + 10) / (sec(R[b, p + v]) + 10)) for v in vs if (a, p + v) in R and (b, p + v) in R] for p in ps}; g = {p: v for p, v in g.items() if v}
    m = [sum(v) / len(v) for v in g.values()]; n = len(m); rnd = random.Random(1)
    if not n: return "-"
    bs = sorted(sum(m[rnd.randrange(n)] for _ in m) / n for _ in range(10000)); s = [sum(ok(R[t, p + v]) for p in g for v in vs if (t, p + v) in R) for t in (b, a)]
    return f"{math.exp(sum(m)/n):.3f} [{math.exp(bs[249]):.3f}, {math.exp(bs[9749]):.3f}] 問題 {n} 解けた {s[0]}→{s[1]}"
print("並び", V["3 通り"], "本数", len(R))
for a, b in (("h", "def"), ("s", "def"), ("h", "s")): print(f"{a} / {b}: " + " | ".join(f"{k} {ratio(a, b, v)}" for k, v in V.items()))
T = {}; op = {}; diff = []
def log(t, q):
    try: return gzip.open(L / f"kc_{t}_{q}_s1.log.gz", "rt").read()
    except FileNotFoundError: return ""
sig = lambda t, q: (R[t, q]["result"].get("nodes"), (re.search(r"RANGECHK: dual simplex iterations (\d+)", log(t, q)) or [0, None])[1])
for t, q in list(R):
    if t != "h": continue
    m = re.search(r"REORDER h gate:.*; (\w+) \(([\d.]+)s\)", log("h", q))
    if not m: print("門の行なし", q); continue
    op[q] = m[1] == "open"; T[q] = float(m[2])
    if not op[q] and ("def", q) in R and ok(R["h", q]) and ok(R["def", q]) and sig("h", q) != sig("def", q): diff.append(q)
for v in V["3 通り"]: x = [o for q, o in op.items() if ("__" + q.partition("__")[2] if "__" in q else "") == v]; print("門が開いた", v or "×1", sum(x), "/", len(x))
print("門が閉じたのに道筋が既定と違う", diff)
w = sorted(((T[q] / max(sec(R["def", q]), 1e-3), T[q], q) for q in T if ("def", q) in R), reverse=True); print("門の秒: 解く秒の 1% を超える", sum(x[0] > .01 for x in w), "/", len(w), [(q, t, round(f, 3)) for f, t, q in w[:5]])
O = {}
for (t, q), r in R.items():
    if ok(r): O.setdefault(q.split("__")[0], []).append(r["result"]["objective"])
print("目的の不一致", [p for p, v in O.items() if max(v) - min(v) > 1e-6 * max(1, abs(v[0]))], "落ち・止まり", [k for k, r in R.items() if r["result"]["status"] in ("crash", "hang")])
f = lambda t, q: "-" if (t, q) not in R else f"{sec(R[t,q]):.1f}" if ok(R[t, q]) else "TL"
print("問題 | 既定 | s | h (並びの順は上)")
for p in ps: print(p, *("/".join(f(t, p + v) for v in V["3 通り"]) for t in ("def", "s", "h")), sep=" | ")
