"""段 2 の集計。python3 sum2.py 印.json 結果.jsonl ... > sum_s2.txt (決めは README.md)。組 = P58・A・合わせて、95% は問題単位の選び直し。"""
import gzip, json, math, random, re, sys
from pathlib import Path
L = Path(__file__).resolve().parents[1] / "removeC_20261224" / "logs"
ok = lambda r: r["result"]["status"].lower() == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
G = json.load(open(sys.argv[1])); P = json.load(open("problems2.json")); R = {}
for r in (json.loads(l) for f in sys.argv[2:] for l in open(f)): r["sig"] = G.get(f"{r['tag']}_{r['problem']}_s{r['seed']}"); R[(r["tag"][3:], r["problem"])] = r
H = json.load(open("decide_h.json"))  # h は新しく測らず、元のままなら既定、並べ直すなら g の結果
for q, u in H.items():
    r = R.get(("def" if u == "original" else "g", q))
    if r: R[("h", q)] = r
def ratio(num, den, vs, grp):
    g = {}; n = [0, 0]
    for p, q in P.items():
        if grp not in (q, "合"): continue
        for v in vs:
            a, c = R.get((den, p + v)), R.get((num, p + v))
            if a and c: g.setdefault(p, []).append(math.log((sec(c) + 10) / (sec(a) + 10))); n[0] += ok(a); n[1] += ok(c)
    if not g: return "-"
    ks = sorted(g); rnd = random.Random(1); bs = []; al = [x for v in g.values() for x in v]
    for _ in range(10000):
        s = [x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(sum(s) / len(s))
    bs.sort(); return f"{math.exp(sum(al)/len(al)):.3f} [{math.exp(bs[249]):.3f}, {math.exp(bs[9749]):.3f}] n={len(al)} 解けた {n[0]}→{n[1]}"
V = {"×1": [""], "q1": ["__q1"], "q2": ["__q2"], "q1・q2": ["__q1", "__q2"], "3 通り": ["", "__q1", "__q2"]}
for num, den in (("g", "def"), ("h", "def"), ("s", "def"), ("g", "s"), ("h", "s")):
    for grp in ("合", "P58", "A"):
        print(f"== {num} / {den} {grp}: " + " | ".join(f"{k} {ratio(num, den, v, grp)}" for k, v in V.items()))
print("== 選んだ形と、元のままの組の道筋")
for t in "sg":
    for k in ("×1", "q1", "q2"):
        kept = []; diff = []; dec = 0; ov = 0.0
        for p in P:
            q = p + V[k][0]; a, c = R.get(("def", q)), R.get((t, q))
            if not a or not c: continue
            try: m = re.search(rf"MIP: REORDER {t}:.*?use (\w+) \((?:order [\d.]+s, )?total ([\d.]+)s", gzip.open(L / f"k2_{t}_{q}_s1.log.gz", "rt").read())
            except FileNotFoundError: m = None
            if not m: continue
            dec += 1; ov = max(ov, float(m[2]))
            if m[1] == "original":
                kept.append(q)
                if ok(a) and ok(c) and (a["result"]["nodes"], a["sig"]) != (c["result"]["nodes"], c["sig"]): diff.append(q)
        print(t, k, f"元のまま {len(kept)} / {dec}、手間の最大 {ov:.2f} 秒、元のままなのに道筋が違う {diff}")
obj = {}
for (t, p), r in R.items():
    if ok(r): obj.setdefault(p.split("__")[0], []).append(r["result"]["objective"])
print("目的の不一致", [p for p, v in obj.items() if max(v) - min(v) > 1e-6 * max(1, abs(v[0]))], "落ち・止まり", [k for k, r in R.items() if r["result"]["status"] in ("crash", "hang")])
f = lambda r: "-" if not r else f"{sec(r):.1f}" if ok(r) else "TL"
print("問題 | 既定 ×1/q1/q2 | s | g | h")
for p in P: print(P[p], p, *("/".join(f(R.get((t, p + v))) for v in V["3 通り"]) for t in ("def", "s", "g", "h")), sep=" | ")
