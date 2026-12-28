"""関門の集計。python3 sumg.py res_gate_t1.jsonl > sum_gate.txt (決めは README.md)。g・h は既定と k の結果から作る。"""
import gzip, json, math, random, re, sys
from pathlib import Path
L = Path(__file__).resolve().parents[1] / "removeC_20261224" / "logs"
ok = lambda r: r["result"]["status"].lower() == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
R = {(r["tag"][3:], r["problem"]): r for r in map(json.loads, open(sys.argv[1]))}
ps = json.load(open("problems1.json"))["scat"]; V = ["", "__q3", "__q4"]; B = {}
for p in ps:
    for v in V:
        try: m = re.search(r"REORDER k:.*original ([\d.]+) reordered ([\d.]+)", gzip.open(L / f"kg_k_{p+v}_s1.log.gz", "rt").read())
        except FileNotFoundError: m = None
        if m: B[p + v] = (float(m[1]), float(m[2]))
kept = {"g": [], "h": []}
for q, (b0, b1) in B.items():
    p = q.split("__")[0]; br = sum(B[p + v][0] for v in V[1:] if p + v in B) / max(1, sum(p + v in B for v in V[1:]))
    for t, keep in (("g", b0 <= b1), ("h", b0 <= b1 or b0 <= (b1 + br) / 2)):
        if keep: kept[t].append(q)
        x = R.get(("def" if keep else "k", q))
        if x: R[(t, q)] = x
def ratio(num, den, vs):
    g = {}; n = [0, 0]
    for p in ps:
        for v in vs:
            a, c = R.get((den, p + v)), R.get((num, p + v))
            if a and c: g.setdefault(p, []).append(math.log((sec(c) + 10) / (sec(a) + 10))); n[0] += ok(a); n[1] += ok(c)
    if not g: return "-"
    ks = sorted(g); rnd = random.Random(1); al = [x for v in g.values() for x in v]; bs = []
    for _ in range(10000):
        s = [x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(sum(s) / len(s))
    bs.sort(); return f"{math.exp(sum(al)/len(al)):.3f} [{math.exp(bs[249]):.3f}, {math.exp(bs[9749]):.3f}] n={len(al)} 解けた {n[0]}→{n[1]}"
for a, b in (("k", "def"), ("s", "def"), ("g", "def"), ("h", "def"), ("k", "s")): print(f"{a} / {b}: q3・q4 {ratio(a, b, V[1:])} | ×1 {ratio(a, b, V[:1])}")
for t in ("def", "s", "k"):
    X = [math.log((sec(R[t, p + v]) + 10) / (sec(R[t, p]) + 10)) for p in ps for v in V[1:] if (t, p + v) in R and (t, p) in R]
    if X: print(f"{t}: q3・q4 / ×1 {math.exp(sum(X)/len(X)):.3f}")
for t in "gh": print(t, "元のまま: ×1", sum("__" not in q for q in kept[t]), "q3・q4", sum("__" in q for q in kept[t]), kept[t])
O = {}
for (t, q), r in R.items():
    if ok(r): O.setdefault(q.split("__")[0], []).append(r["result"]["objective"])
print("目的の不一致", [p for p, v in O.items() if max(v) - min(v) > 1e-6 * max(1, abs(v[0]))], "落ち・止まり", [k for k, r in R.items() if r["result"]["status"] in ("crash", "hang")])
f = lambda t, q: "-" if (t, q) not in R else (f"{sec(R[t,q]):.1f}" if ok(R[t, q]) else "TL") + f"/{R[t,q]['result'].get('nodes')}"
print("問題 | 乱れ (元→k) ×1・q3 | 既定 ×1 q3 q4 | s | k")
for p in ps: print(p, " ".join("%.2f→%.2f" % B[p + v] for v in V[:2] if p + v in B), *(" ".join(f(t, p + v) for v in V) for t in ("def", "s", "k")), sep=" | ")
