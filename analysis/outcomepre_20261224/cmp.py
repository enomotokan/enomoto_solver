"""腕の比べ (README §4 の計算)。python3 cmp.py 基準の札 札[,札...] res.jsonl...
(秒 + 10) の相乗平均の比 (時間切れは上限の秒)、同じ道筋 (ノード数と状態が同じ) の組を 1 とみた比、問題で引き直す 95% 区間、解けた数、大きく動いた組。"""
import collections, json, math, random, sys
base, tags, R = sys.argv[1], sys.argv[2].split(","), {}
for f in sys.argv[3:]:
    for r in map(json.loads, open(f)):
        R[r["tag"], r["problem"], r["seed"], r["threads"]] = r
def sec(r):
    q = r["result"]; return min(q.get("time") or r["tl"], r["tl"]) if q.get("status") in ("optimal", "infeasible") else r["tl"]
def ok(r): return r["result"].get("status") in ("optimal", "infeasible")
def gm(d): 
    v = [x for xs in d.values() for x in xs]; return math.exp(sum(v) / len(v)) if v else float("nan")
def ci(d):
    rnd, ps, o = random.Random(1), list(d), []
    for _ in range(2000):
        v = [x for p in rnd.choices(ps, k=len(ps)) for x in d[p]]; o.append(math.exp(sum(v) / len(v)))
    o.sort(); return o[49], o[1949]
for t in tags:
    for seeds in [None] + sorted({k[2] for k in R if k[0] == t}):
        A, B, same, sv, mv, bad, n = collections.defaultdict(list), collections.defaultdict(list), 0, [0, 0], [], [], 0
        for (g, p, s, th), r in R.items():
            b = R.get((base, p, s, th))
            if g != t or b is None or (seeds and s != seeds): continue
            n += 1; x = math.log((sec(r) + 10) / (sec(b) + 10)); A[p].append(x)
            eq = r["result"].get("nodes") == b["result"].get("nodes") and r["result"].get("nodes") is not None
            same += eq; B[p].append(0.0 if eq else x); sv[0] += ok(b); sv[1] += ok(r)
            if not eq and abs(x) > 0.1: mv.append((x, f"{p}/s{s} {sec(b):.1f}->{sec(r):.1f}"))
            o1, o2 = b["result"].get("objective"), r["result"].get("objective")
            if ok(b) and ok(r) and None not in (o1, o2) and abs(o1 - o2) > 1e-4 * max(1, abs(o1)): bad.append((p, s, o1, o2))
        if not n: continue
        l, h = ci(A); l2, h2 = ci(B)
        print(f"{t} 種 {seeds or '全部'}: n={n} 比 {gm(A):.3f} [{l:.3f}, {h:.3f}]、同じ道筋を 1 として {gm(B):.3f} [{l2:.3f}, {h2:.3f}] (同じ {same})、解けた {sv[0]}→{sv[1]}、食い違い {bad}")
        if seeds is None: print("   動いた: " + ", ".join(m for _, m in sorted(mv)))
