"""机上の合成: h の門が開いたら s、閉じたら既定。python3 synth_hs.py > synth_hs.txt (決めは README.md)"""
import json, math, random, re
ok = lambda r: r["result"]["status"].lower() == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
H = json.load(open("decide_h.json")); R = {}; G = {}
for f, t, g in (("res_ro_t1.jsonl", "ro", "P58"), ("res_ow3_t1.jsonl", "ow3", "A")):
    for r in map(json.loads, open("../reorder_20261227/" + f)):
        if r["seed"] == 1 and r["tag"] in (t + "_def", t + "_s"): R[(r["tag"].split("_")[1], r["problem"])] = r; G[r["problem"].split("__")[0]] = g
for q, u in H.items(): R[("hs", q)] = R[("def" if u == "original" else "s", q)]
V = {"×1": [""], "q1・q2": ["__q1", "__q2"], "3 通り": ["", "__q1", "__q2"]}
def ratio(a, b, vs, grp):
    g = {p: [math.log((sec(R[a, p + v]) + 10) / (sec(R[b, p + v]) + 10)) for v in vs] for p in G if grp in ("合", G[p])}
    m = [sum(v) / len(v) for v in g.values()]; rnd = random.Random(1); n = len(m)
    bs = sorted(sum(m[rnd.randrange(n)] for _ in m) / n for _ in range(10000))
    s = [sum(ok(R[t, p + v]) for p in g for v in vs) for t in (b, a)]
    return f"{math.exp(sum(m)/n):.3f} [{math.exp(bs[249]):.3f}, {math.exp(bs[9749]):.3f}] 解けた {s[0]}→{s[1]}"
for a, b in (("hs", "def"), ("s", "def"), ("hs", "s")):
    for grp in ("合", "P58", "A"): print(f"{a} / {b} {grp}: " + " | ".join(f"{k} {ratio(a, b, v, grp)}" for k, v in V.items()))
for k, v in (("×1", ""), ("q1", "__q1"), ("q2", "__q2")): print(k, "門が開いた", sum(H[p + v] != "original" for p in G), "/", len(G))
T = {m[1]: float(m[2]) for m in (re.search(r"^(\S+) .*total ([\d.]+)s", l) for l in open("breaks.txt")) if m}
x = sorted(T.values()); fr = sorted(((T[q] / max(sec(R["def", q]), 1e-3), T[q], q) for q in T), reverse=True)
print(f"門の計算の秒: 中央値 {x[len(x)//2]:.3f}、合計 {sum(x):.1f} / 既定の解く秒の合計 {sum(sec(R['def', q]) for q in T):.0f}、大きい割合の順", [(q, t, round(f, 3)) for f, t, q in fr[:6]], "1% を超える組", sum(f > .01 for f, _, _ in fr))
print("×1 で門が開いた問題 (既定 → s の秒)", [(p, round(sec(R['def', p]), 1), round(sec(R['s', p]), 1)) for p in G if H[p] != "original"])
