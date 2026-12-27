"""CUTOBS の 3 腕 (既定 c3_def・=1 c3_i・=2 c3_2) の比べ。python3 sum_cutobs3.py [-v]   (res_cutobs3_CONFLEVELS.jsonl と logs_CONFLEVELS/ を読む)
比は (秒+10) の比の幾何平均 (時間切れは上限の秒)、95% は問題を引き直した bootstrap (同じ問題の並びは一緒に引く)。
P58 の ×1・q1・q2 (174 組) のうち、前の計測 (res_cutobs) で =1 の記録が 0 の組は流さず 1 と置く。rout の q3・q4 は全体に入れず、別に出す。"""
import collections, gzip, json, math, random, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}
for l in open(D / "res_cutobs3_CONFLEVELS.jsonl"):
    r = json.loads(l); R[r["problem"], r["tag"]] = r
ALL = sorted({json.loads(l)["problem"] for l in open(D / "res_cutobs_CONFLEVELS.jsonl")})
J = {j[0] for j in json.load(open(D / "jobs_cutobs3_CONFLEVELS.json"))}
ok = lambda r: r["result"]["status"] == "optimal"; sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
def cnt(t, p):
    t = gzip.open(D / f"logs_CONFLEVELS/{t}_{p}_s1.log.gz", "rt").read()
    m = re.findall(r"CUTOBS: children cut off by the LP bound (\S+), gains recorded (\S+) \(mean (\S+)\), ratio .*? mean (\S+) over (\S+), above 10 in (\S+), nodes (\S+)", t)
    return [float(x) for x in m[-1]] if m else None
def g(L):
    q = collections.defaultdict(list); [q[p.split("__")[0]].append(x) for p, x in L.items()]; k = sorted(q); rnd = random.Random(1); s = []
    for _ in range(10000):
        v = [x for _ in k for x in q[k[rnd.randrange(len(k))]]]; s.append(math.exp(sum(v) / len(v)))
    s.sort(); return f"{math.exp(sum(L.values()) / len(L)):.3f} [{s[249]:.3f}, {s[9749]:.3f}] n={len(L)}"
for A, B in (("c3_def", "c3_i"), ("c3_def", "c3_2"), ("c3_i", "c3_2")):
    P = [p for p in ALL if p in J and (p, A) in R and (p, B) in R]; print(f"== {B} / {A} (流した組 {len(P)}/{len(J & set(ALL))})")
    if not P: continue
    L = {p: math.log((sec(R[p, B]) + 10) / (sec(R[p, A]) + 10)) for p in P}; F = {p: 0.0 for p in ALL if p not in J} | L
    for n, f in (("×1", lambda p: "__" not in p), ("q1", lambda p: p.endswith("__q1")), ("q2", lambda p: p.endswith("__q2")), ("全部", lambda p: True)):
        r = {p: x for p, x in L.items() if f(p)}
        if r: print(f"{n}: 記録のある組 {g(r)} 解けた {sum(ok(R[p, A]) for p in r)}→{sum(ok(R[p, B]) for p in r)}、記録のない組を 1 と置いた全体 {g({p: x for p, x in F.items() if f(p)})}")
    bad = [p for p in P if ok(R[p, A]) and ok(R[p, B]) and abs(R[p, A]["result"]["objective"] - R[p, B]["result"]["objective"]) > 1e-6 * max(1, abs(R[p, A]["result"]["objective"]))]
    print("目的値の食い違い", bad)
print("crash など", [k for k, r in R.items() if r["result"]["status"] not in ("optimal", "time_limit")])
for t in ("c3_i", "c3_2"):
    C = [c for p in ALL if (p, t) in R and (c := cnt(t, p)) and c[1]]; n = sum(c[4] for c in C)
    if n: print(f"{t}: 打ち切られた子 {sum(c[0] for c in C):.0f}、記録 {sum(c[1] for c in C):.0f}、前の見積もりとの比: 記録ごとの幾何平均 {math.exp(sum(c[4] * math.log(c[3]) for c in C if c[4]) / n):.2f}、問題ごとの中央値 {sorted(c[3] for c in C)[len(C) // 2]:.2f}、10 倍超 {sum(c[5] for c in C) / n:.1%}")
s = lambda r: f"{sec(r):.1f}/{r['result'].get('nodes')}" + ("" if ok(r) else "*") if r else "-"
print("rout (秒/ノード、* は時間切れ、既定・=1・=2)")
for p in ("rout", "rout__q1", "rout__q2", "rout__q3", "rout__q4"): print(" ", p, *(s(R.get((p, t))) for t in ("c3_def", "c3_i", "c3_2")))
if "-v" in sys.argv:
    for p in sorted(J & set(ALL)): print(p, *(s(R.get((p, t))) for t in ("c3_def", "c3_i", "c3_2")))
