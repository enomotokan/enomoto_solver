"""ceil_cuts.md の集計: python3 arm_ana.py res_arm*.jsonl
比 = (腕の秒 + 10) / (def の秒 + 10) の相乗平均 (時間切れは 300 秒)。区間は問題で引き直す bootstrap (2000 回)。
道筋が同じ組 = 両方 optimal でノード数が同じ。両方時間切れの組は比が 1 になる。天井 = 一つ抜き (README 4.1)。NOISY = 揺れの大きい問題 (HEAD5)。"""
import json, math, random, sys
TL = 300.0; NOISY = {"mc11", "timtab1", "noswot"}
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); R[(r["problem"], r["seed"], r["tag"][3:])] = r["result"]
bad = [(k, v["status"]) for k, v in R.items() if v["status"] not in ("optimal", "infeasible", "time_limit")]
if bad: print("注意: ほかの終わり方", bad)
ob = {}
for k, v in R.items():
    if v["status"] == "optimal": ob.setdefault(k[0], []).append(v["objective"])
print("最適値の食い違い:", [p for p, v in ob.items() if max(v) - min(v) > 1e-4 * max(1, abs(v[0]))] or "なし")
t = lambda r: min(r.get("time") or TL, TL) if r["status"] in ("optimal", "infeasible") else TL
gm = lambda x: math.exp(sum(map(math.log, x)) / len(x))
def ci(byp):
    if not byp: return "-"
    random.seed(1); ps = list(byp); v = sorted(gm([x for p in random.choices(ps, k=len(ps)) for x in byp[p]]) for _ in range(2000))
    return f"{gm([x for b in byp.values() for x in b]):.3f} [{v[50]:.3f}, {v[1949]:.3f}]"
for name, arms in (("候補 1 PATH_AGG_MAX_LEN", ("pl3", "pl12")), ("候補 2 NODE_CUT_MAXLEN_MIN", ("ml25", "ml100"))):
    P = {}
    for p, s, a in R:
        if all((p, s, b) in R for b in ("def",) + arms): P.setdefault(p, set()).add(s)
    seeds = sorted(set().union(*P.values())) if P else []
    q = lambda p, s, a: (t(R[p, s, a]) + 10) / (t(R[p, s, "def"]) + 10)
    same = lambda p, s, a: R[p, s, a]["status"] == R[p, s, "def"]["status"] == "optimal" and R[p, s, a].get("nodes") == R[p, s, "def"].get("nodes")
    def pick(p, ss): return min(("def",) + arms, key=lambda a: gm([t(R[p, s, a]) + 10 for s in ss]))
    print(f"\n### {name} ({len(P)} 問、組 {sum(map(len, P.values()))})\n\n| 腕 | " + " | ".join(f"種 {s}" for s in seeds) + " | まとめ [95%] | 同じ道筋を 1 と数えた比 | 3 問を除いた比 | 同じ道筋の組 | 解けた def → 腕 |\n|---" * 1 + "|---" * (len(seeds) + 5) + "|")
    for a in arms:
        f = lambda one=False, ex=(), ss=None: {p: v for p in P if p not in ex and (v := [1.0 if one and same(p, s, a) else q(p, s, a) for s in sorted(P[p]) if ss is None or s in ss])}
        ns = sum(same(p, s, a) for p in P for s in P[p]); sol = [sum(R[p, s, b]["status"] == "optimal" for p in P for s in P[p]) for b in ("def", a)]
        print(f"| {a} | " + " | ".join(f"{gm([x for v in f(ss=[s]).values() for x in v]):.3f}" for s in seeds) + f" | {ci(f())} | {ci(f(True))} | {ci(f(ex=NOISY))} | {ns} | {sol[0]} → {sol[1]} |")
    if len(seeds) > 1:
        B = {p: [1.0 if (a := pick(p, P[p] - {s})) == "def" else q(p, s, a) for s in sorted(P[p])] for p in P if len(P[p]) > 1}
        print(f"\n問題ごとに選ぶ天井 (一つ抜き): {ci(B)}、3 問を除く {ci({p: v for p, v in B.items() if p not in NOISY})}")
    print(f"\n| 問題 | def 秒 | {arms[0]} の比 | {arms[1]} の比 | 種ごとの最良 (5% 未満の差は def) |\n|---|---|---|---|---|")
    for p in P:
        ss = sorted(P[p]); w = []
        for s in ss:
            a = min(arms, key=lambda a: q(p, s, a)); w.append(a if q(p, s, a) < 0.95 and not same(p, s, a) else "def")
        c = lambda a: " ".join(f"{q(p, s, a):.2f}" + ("=" if same(p, s, a) else "") for s in ss)
        print(f"| {p} | " + " ".join(f"{t(R[p, s, 'def']):.0f}" for s in ss) + f" | {c(arms[0])} | {c(arms[1])} | {' '.join(w)}{' ◎' if len(ss) > 2 and len(set(w)) == 1 and w[0] != 'def' else ''} |")
