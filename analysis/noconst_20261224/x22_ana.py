"""15 個 (b3,b4,b9) と先に既定になった 20 個 (b6,b7) の効きの重なり: python3 x22_ana.py res_x22_t1.jsonl。1T の手間 (TICKS の total) で比べる (秒は使わない)。
札: x00 どちらもなし、x20 = 20 個だけ、x15 = 15 個だけ、x35 = 両方 (新しい既定)。4 腕とも解けた組だけ。区間は問題で引き直す bootstrap 95%。
重なり = (x35 / x20) ÷ (x15 / x00)。1 なら 15 個の効きは 20 個の有無によらない。"""
import collections, gzip, json, math, random, re, sys
L = "../removeC_20261224/logs/"; R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R[r["tag"], r["problem"], r["seed"]] = r["result"]
def tk(t, p, s): m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"{L}{t}_{p}_s{s}.log.gz", "rt").read(), re.M); return int(m[-1]) if m else 0  # 0 = TICKS の行が出る前に解けた
A = ("x00", "x20", "x15", "x35"); K = sorted({k[1:] for k in R}); D = collections.defaultdict(list); rows = []; st = collections.Counter(); bad = []; nt = []; same = [0, 0]
for p, s in K:
    r = [R.get((a, p, s)) for a in A]
    if None in r: continue
    for a, x in zip(A, r): st[a, x["status"]] += 1
    ob = [x["objective"] for x in r if x["status"] == "optimal"]
    if ob and max(ob) - min(ob) > 1e-6 * max(1, abs(ob[0])): bad.append((p, s, ob))
    if any(x["status"] not in ("optimal", "infeasible") for x in r): continue
    t = [tk(a, p, s) for a in A]
    if 0 in t: nt.append((p, s, t, [x["nodes"] for x in r])); continue
    t = [math.log(x) for x in t]; g0, g1 = t[2] - t[0], t[3] - t[1]; same[0] += abs(g0) < 1e-5; same[1] += abs(g1) < 1e-5
    D[p].append((g0, g1, g1 - g0)); rows.append((g1 - g0, p, s, g0, g1, [x["nodes"] for x in r]))
def ci(i):
    P = list(D); q = random.Random(1); f = lambda S: math.exp(sum(x[i] for p in S for x in D[p]) / sum(len(D[p]) for p in S)); b = sorted(f(q.choices(P, k=len(P))) for _ in range(4000)); return "%.3f [%.3f, %.3f]" % (f(P), b[100], b[3899])
print("状態", dict(st)); print("目的値の違い", bad or "なし"); print("TICKS の行のない組 (集計から外す)", nt)
print("4 腕とも解けた組", len(rows), "15 個で手間の同じ組: 20 個なし", same[0], "あり", same[1])
print("15 個の効き (20 個なし)", ci(0)); print("15 個の効き (20 個あり)", ci(1)); print("重なり", ci(2))
print("重なりが 1.2 倍より大きい組:")
for d, p, s, a, b, n in sorted(rows, key=lambda x: -abs(x[0])):
    if abs(d) > math.log(1.2): print("  %s 種 %d ×%.2f (15 個の効き %.2f → %.2f) ノード %s" % (p, s, math.exp(d), math.exp(a), math.exp(b), n))
