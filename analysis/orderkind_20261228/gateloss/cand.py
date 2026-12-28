"""門の判定の見直し案を、すでにある記録に当てる (新しい計測なし)。合成 108 問 (×1・q1・q2) と実測 29 問 (×1・q5〜q8、元の版)。閉じる組は比 1 とする。python3 gateloss/cand.py > gateloss/cand.txt
今: b0 > (b1+br)/2。A: 今 + b1 < br。B: 今 + b1 <= b0/2 (並べ直すと乱れが半分以下)。C: 今 + b0 と br の差が b0 と b1 の差の 1/2 以下 (混ぜた並びに 2 倍近い)。"""
import json, math, random, re, gzip, glob
ok = lambda r: r["result"]["status"].lower() == "optimal"; sec = lambda r: math.log((r["result"]["time"] if ok(r) else r["tl"]) + 10)
L = lambda f: list(map(json.loads, open(f))); H = json.load(open("decide_h.json"))
def ci(v):
    n = len(v); rnd = random.Random(1); b = sorted(sum(v[rnd.randrange(n)] for _ in v) / n for _ in range(10000)); return f"{math.exp(sum(v)/n):.3f} [{math.exp(b[249]):.3f}, {math.exp(b[9749]):.3f}]"
PAT = re.compile(r"original (\S+) arranged (\S+) shuffled ([\d.]+)"); G = {}
for l in open("gate_h_light.txt"):
    if m := PAT.search(l): G[l.split()[0]] = tuple(map(float, m.groups()))
Q = {}
for f in glob.glob("../removeC_20261224/logs/kc_h_*_s1.log.gz"):
    try: m = PAT.search(gzip.open(f, "rt", errors="replace").read())
    except EOFError: m = None
    if m: Q[re.search(r"kc_h_(.*)_s1\.log", f)[1]] = tuple(map(float, m.groups()))
RULE = {"今": lambda a, b, r: True, "A": lambda a, b, r: b < r, "B": lambda a, b, r: b <= a / 2, "C": lambda a, b, r: 2 * abs(r - a) <= a - b}
base = lambda a, b, r: b == b and a > b and a > (b + r) / 2
S = {}
for f, d, s in (("res_ro_t1", "ro_def", "ro_s"), ("res_ow3_t1", "ow3_def", "ow3_s")):
    R = {(r["tag"], r["problem"]): sec(r) for r in L(f"../reorder_20261227/{f}.jsonl") if r["seed"] == 1}
    for (t, q) in list(R):
        if t == d and (s, q) in R and q in H: S[q] = (0.0 if H[q] == "original" else R[s, q] - R[d, q], G.get(q))
R = {(r["tag"][3:], r["problem"]): sec(r) for f in ("res_conf_t1", "res_q78_t1") for r in L(f + ".jsonl")}; M = {q: (R["h", q] - R["def", q], Q.get(q)) for t, q in R if t == "h"}
for n, D in (("合成", S), ("実測", M)):
    print(n, "入力", len(D), "乱れの記録なし", [q for q, v in D.items() if v[1] is None][:5])
    for k, u in RULE.items():
        o = {q: bool(v[1] and base(*v[1]) and u(*v[1])) for q, v in D.items()}; p = sorted({q.split("__")[0] for q in D})
        a = [D[x][0] * o[x] for x in p]; b = [(lambda w: sum(w) / len(w))([D[q][0] * o[q] for q in D if q.startswith(x + "__q")]) for x in p]
        nx, nq = sum(o[x] for x in p), sum(v for q, v in o.items() if "__q" in q)
        print(f"  {k}: 開く ×1 {nx}/{len(p)} q {nq}/{len(D)-len(p)} | ×1 {ci(a)} | q {ci(b)} | 主 {ci([x/3+2/3*y for x, y in zip(a, b)])}")
O = {}
for r in map(json.loads, open("defh/nodes.jsonl")):
    if r["v"] == "def" and any("use reordered" in x for x in r["ro"]): O[r["p"]] = tuple(map(float, PAT.search(" ".join(r["ro"])).groups()))
print("元の並びで並べ直す 42 問のうち各案で閉じる物")
for k, u in RULE.items(): print(" ", k, sorted(p for p, v in O.items() if not u(*v)))
