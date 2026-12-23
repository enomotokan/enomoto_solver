"""候補 X: 「成果 ÷ 手間が大きい問題ほど dbl が良い」か (HEAD5 の問い)。python3 rel.py [接尾辞 _t4] res_*.jsonl
- r = def の腕の 節約した反復の見積もり ÷ 使った強分枝の反復 (SBEARN の模型。深さは DYNCOUNT にないので、部分木の手間を掛けない
  「節約の割合の和 ÷ 反復 × 1000」と「切れた子 ÷ 反復 × 1000」を別々に出す)。時間の比 = (秒 + 10) の比、時間切れは上限の秒。
- x の列 = dbl の腕で、既定なら始めから予算切れだったノードでの成果 (反復 1000 あたりの節約の割合・切れた子)。
- 同じ道筋 (ノード数が def と同じ) の組は比を 1 とみた値も並べる。順位相関は問題ごとの平均で、並べ替え検定の両側の p を添える。"""
import json, math, random, sys, collections
a = sys.argv[1:]; suf = a.pop(0) if a and not a[0].endswith(".jsonl") else ""
R = {}
for f in a:
    for l in open(f):
        r = json.loads(l)
        t = r["tag"]
        if not t.startswith("sbquot_") or t.endswith("_t4") != (suf == "_t4"): continue
        R[(r["problem"], r["seed"], t[7:].removesuffix("_t4"))] = r
def sec(r):
    res = r["result"]; return min(res.get("time") or r["tl"], r["tl"]) if res.get("status") in ("optimal", "infeasible") else r["tl"]
gm = lambda x: math.exp(sum(x) / len(x))
def rate(rs, k, it): return 1e3 * sum(r["dyncount"][k] for r in rs) / max(1, sum(r["dyncount"][it] for r in rs))
rows = []; allr = collections.defaultdict(dict)
for p in dict.fromkeys(k[0] for k in R):
    S = sorted({s for (q, s, _) in R if q == p and all((p, s, x) in R for x in ("half", "def", "dbl"))})
    if not S: continue
    D = [R[(p, s, "def")] for s in S]; B = [R[(p, s, "dbl")] for s in S]; row = [p, len(S)]
    row.append("・".join(f"{sec(d):.0f}" for d in D))
    for x in ("half", "dbl"):
        l = [math.log((sec(R[(p, s, x)]) + 10) / (sec(d) + 10)) for s, d in zip(S, D)]
        same = [R[(p, s, x)]["result"].get("nodes") == d["result"].get("nodes") for s, d in zip(S, D)]
        allr[x][p] = (l, [0.0 if e else v for v, e in zip(l, same)]); row.append(gm(l))
    row += [rate(D, "sbq_frac_e6", "sbq_iter") / 1e6, rate(D, "sbq_cut", "sbq_iter"), rate(B, "sbq_x_frac_e6", "sbq_x_iter") / 1e6, rate(B, "sbq_x_cut", "sbq_x_iter"),
            sum(r["dyncount"]["sbq_x_node"] for r in B), sum(r["dyncount"]["sbq_x_iter"] for r in B) / max(1, sum(r["dyncount"]["sbq_iter"] for r in B))]
    row.append(all(sum(r["dyncount"][k] for r in D) == 0 for k in ("sbq_sel",))); rows.append(row)
print("| 問題 | 種 | def の秒 | half/def | dbl/def | def の節約の割合 /千反復 | def の切れた子 /千反復 | dbl の予算切れの所の節約 /千 | 同 切れた子 /千 | 同 ノード | 同 反復の割合 |"); print("|" + "---|" * 11)
for r in rows: print(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]:.3f} | {r[4]:.3f} | {r[5]:.3f} | {r[6]:.2f} | {r[7]:.3f} | {r[8]:.2f} | {r[9]} | {r[10]:.2f} |")
random.seed(1)
for x in ("half", "dbl"):
    for k, n in ((0, ""), (1, " (同じ道筋は 1)")):
        v = {p: t[k] for p, t in allr[x].items()}; ps = list(v)
        bs = sorted(gm([y for q in random.choices(ps, k=len(ps)) for y in v[q]]) for _ in range(2000))
        print(f"{x}/def{n}: {gm([y for l in v.values() for y in l]):.3f} [{bs[50]:.3f}, {bs[1949]:.3f}] ({len(ps)} 問)")
def rank(v):
    o = sorted(range(len(v)), key=lambda i: v[i]); q = [0.0] * len(v); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
        for m in range(i, j + 1): q[o[m]] = (i + j) / 2
        i = j + 1
    return q
def corr(a, b):
    a, b = rank(a), rank(b); ma, mb = sum(a) / len(a), sum(b) / len(b)
    d = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)); return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / d if d else 0.0
W = [r for r in rows if not r[11]]  # 分枝の選びがある問題だけ
for i, n in ((5, "def の節約の割合"), (6, "def の切れた子"), (7, "予算切れの所の節約"), (8, "予算切れの所の切れた子")):
    for j, x in ((4, "dbl/def"), (3, "half/def")):
        u, v = [r[i] for r in W], [r[j] for r in W]; c = corr(u, v); n0 = 5000
        pv = sum(abs(corr(u, random.sample(v, len(v)))) >= abs(c) - 1e-12 for _ in range(n0)) / n0
        print(f"順位相関 {n} × {x}: {c:+.2f} (p {pv:.2f}、{len(W)} 問)")
