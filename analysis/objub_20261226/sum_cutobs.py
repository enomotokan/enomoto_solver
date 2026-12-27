"""CUTOBS (札 ci_i) と既定 (ci_def) の対の比べ。python3 sum_cutobs.py [-v]   (res_cutobs_CONFLEVELS.jsonl と logs_CONFLEVELS/ を読む)
比は (秒+10) の比の幾何平均 (時間切れは上限の秒)、95% は問題を引き直した bootstrap (同じ問題の並びは一緒に引く)。
打ち切られた子が 1 度も出ない組は道筋が同じなので比を 1 と置く。"""
import collections, gzip, json, math, random, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}
for l in open(D / "res_cutobs_CONFLEVELS.jsonl"):
    r = json.loads(l); R[r["problem"], r["tag"]] = r
ok = lambda r: r["result"]["status"] == "optimal"; sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
P = [p for p, t in R if t == "ci_i" and (p, "ci_def") in R]; L = {}; Z = []; odd = []; bad = []; T = []
for p in P:
    a, b = R[p, "ci_def"], R[p, "ci_i"]; t = gzip.open(D / f"logs_CONFLEVELS/ci_i_{p}_s1.log.gz", "rt").read()
    m = re.findall(r"CUTOBS: children cut off by the LP bound (\S+), gains recorded (\S+) \(mean (\S+)\), ratio .*? mean (\S+) over (\S+), above 10 in (\S+), nodes (\S+)", t)
    c = [float(x) for x in m[-1]] if m else None; x = (sec(b) + 10) / (sec(a) + 10)
    if not c or c[1] == 0:
        Z.append(p)
        if ok(a) and ok(b) and a["result"]["nodes"] != b["result"]["nodes"]: odd.append(p)
        x = 1.0
    L[p] = math.log(x)
    if ok(a) and ok(b) and abs(a["result"]["objective"] - b["result"]["objective"]) > 1e-6 * max(1, abs(a["result"]["objective"])): bad.append(p)
    T.append((x, p, a["result"]["status"], round(sec(a), 1), a["result"].get("nodes"), b["result"]["status"], round(sec(b), 1), b["result"].get("nodes"), c))
def g(ps):
    q = collections.defaultdict(list); [q[p.split("__")[0]].append(L[p]) for p in ps]; k = sorted(q); rnd = random.Random(1); s = []
    for _ in range(10000):
        v = [x for _ in k for x in q[k[rnd.randrange(len(k))]]]; s.append(math.exp(sum(v) / len(v)))
    s.sort(); return f"{math.exp(sum(L[p] for p in ps) / len(ps)):.3f} [{s[249]:.3f}, {s[9749]:.3f}] n={len(ps)} 解けた {sum(ok(R[p, 'ci_def']) for p in ps)}→{sum(ok(R[p, 'ci_i']) for p in ps)}"
for n, f in [("×1", lambda p: "__" not in p), ("q1", lambda p: p.endswith("__q1")), ("q2", lambda p: p.endswith("__q2")), ("全部", lambda p: True), ("記録のある組だけ", lambda p: p not in Z)]:
    ps = [p for p in P if f(p)]
    if ps: print(n, g(ps))
C = [t[-1] for t in T if t[-1] and t[-1][1]]; n = sum(c[4] for c in C)
print(f"記録のない組 {len(Z)} (両方解けてノード数が違う {odd})、目的値の食い違い {bad}、crash {[k for k, r in R.items() if r['result']['status'] == 'crash']}")
if C: print(f"打ち切られた子 {sum(c[0] for c in C):.0f}、記録 {sum(c[1] for c in C):.0f}、前の見積もりとの比: 記録ごとの幾何平均 {math.exp(sum(c[4] * math.log(c[3]) for c in C if c[4]) / n):.2f}、問題ごとの中央値 {sorted(c[3] for c in C)[len(C) // 2]:.2f}、10 倍超 {sum(c[5] for c in C) / n:.1%}")
if "-v" in sys.argv:
    for t in sorted(T, key=lambda t: t[0]): print(" ".join(map(str, (round(t[0], 2),) + t[1:])))
