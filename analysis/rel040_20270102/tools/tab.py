"""runs.jsonl の集計: tab.py [x1 q1 r60 lp redo_q2 redo_q3 ...]。秒の比 (B+10)/(A+10) の幾何平均と 95% の幅、解けた数、runs_h*.jsonl (手伝いの台の r60) も読む。解けない組の解と下界、答えの誤り、後退の候補。
表の B は、x1・q1・lp では aa3ebc942e、x1b・q1b・r60・redo では B2 (直し 5 つを足した版)。最後の「読んだ .so」で見分ける。"""
import json, math, random, sys
from collections import Counter
from pathlib import Path
H = Path(__file__).resolve().parents[1]; F = Path("/home/user/rel040/runs.jsonl"); F = F if F.exists() else H / "runs.jsonl"
S = {p: ("optimal", v["value"]) if v["kind"] == "opt" else ("infeasible", None) for p, v in json.load(open(H.parent / "rel240g_20261228/solu.json")).items() if v["kind"] in ("opt", "inf")}
S.update({p: ("optimal", v) for p, v in json.load(open(H / "ref_extra.json")).items()})  # solu.json にない P58 の 16 問 (HiGHS の最適値)
LR = {p: (v[0], v[1]) for p, v in json.load(open(H.parent / "lp4t_20270101/ref.json")).items()}
name = lambda r: "lp" + r["set"][4:] if r["set"][:4] == "redo" and r["tl"] < 300 else r["set"]  # 測り直しの LP (上限が 300 秒より短い) は lp_q2・lp_q3 の組にする  # noqa: E731
R = {(name(r), r["th"], r["problem"], r["ver"][0]): r for g in [F, *sorted(H.glob("runs_h*.jsonl"))] for r in map(json.loads, open(g))}; OK = ("optimal", "infeasible", "unbounded")
def boot(v):
    rnd = random.Random(0); B = sorted(math.exp(sum(rnd.choices(v, k=len(v))) / len(v)) for _ in range(4000)); return "%.3f [%.3f, %.3f]" % (math.exp(sum(v) / len(v)), B[100], B[3899])
def wrong(s, p, r):
    k = (LR if s[:2] == "lp" else S).get(p); o, b, st = r.get("obj"), r.get("bound"), r["status"]; m = []
    if st in ("crash", "killed"): return [st + str(r.get("err", ""))[-150:]]
    if k and k[0] == "optimal":
        z = k[1]; e = 1e-6 * max(1, abs(z))
        if st in ("infeasible", "unbounded", "infeasible_or_unbounded"): m.append("最適値があるのに " + st)
        if s[:2] != "lp" and b is not None and b > z + e: m.append(f"下界 {b} > 最適値 {z}")
        if s[:2] != "lp" and o is not None and o < z - e: m.append(f"解 {o} < 最適値 {z}")
        if st == "optimal" and abs(o - z) > e and not m: m.append(f"最適と答えた値 {o}、既知の値 {z}")
    elif k and o is not None: m.append(f"既知は {k[0]} なのに解 {o}")
    return m
W = [(k, w, r) for k, r in R.items() if (w := wrong(k[0], k[2], r))]; bad = {k for k, w, r in W}
ok = lambda k: R[k]["status"] in OK and k not in bad; sec = lambda k: min(R[k]["time"], R[k]["tl"]) if ok(k) else R[k]["tl"]  # noqa: E731
L = {}; cand = []
for s in sys.argv[1:] or ["x1", "q1", "lp", "r60"]:
    for th in (4, 1):
        P = [p for (a, b, p, v) in R if (a, b, v) == (s, th, "A") and (s, th, p, "B") in R]
        if not P: continue
        k = lambda p, v: (s, th, p, v)  # noqa: E731
        L[s, th] = X = {p: math.log((sec(k(p, "B")) + 10) / (sec(k(p, "A")) + 10)) for p in P}
        print(f"\n== {s} {th}T {len(P)} 問: 比 {boot(list(X.values()))}  解けた数 {sum(ok(k(p, 'A')) for p in P)} → {sum(ok(k(p, 'B')) for p in P)}  終わり方 A {dict(Counter(R[k(p, 'A')]['status'] for p in P))} B {dict(Counter(R[k(p, 'B')]['status'] for p in P))}")
        if s[:2] == "lp": print("  (秒+1) の比", boot([math.log((sec(k(p, "B")) + 1) / (sec(k(p, "A")) + 1)) for p in P]), " 最大 RSS の比", boot([math.log(R[k(p, "B")]["rss"] / R[k(p, "A")]["rss"]) for p in P if "rss" in R[k(p, "A")] and "rss" in R[k(p, "B")]]))
        B = [X[p] for p in P if ok(k(p, "A")) and ok(k(p, "B"))]; print(f"  両方が解けた {len(B)} 問: {boot(B)}") if B else 0
        C = Counter()
        for p in P:
            a, b = R[k(p, "A")], R[k(p, "B")]
            if s[:2] != "lp" and not (ok(k(p, "A")) and ok(k(p, "B"))):
                for n, sg in (("obj", 1), ("bound", -1)):
                    x, y = a.get(n), b.get(n); x, y = (math.inf * sg if x is None else x), (math.inf * sg if y is None else y)
                    C[n, "同じ" if x == y or (math.isfinite(x) and math.isfinite(y) and abs(x - y) <= 1e-6 * max(1, abs(x))) else "良い" if sg * y < sg * x else "悪い"] += 1
        if C: print("  解けない組: " + "、".join(f"{t} 良い/同じ/悪い {C[n, '良い']}/{C[n, '同じ']}/{C[n, '悪い']}" for n, t in (("obj", "解"), ("bound", "下界"))))
        for p, x in sorted(X.items(), key=lambda t: t[1]):
            if abs(x) >= math.log(1.3) or ok(k(p, "A")) != ok(k(p, "B")):
                a, b = R[k(p, "A")], R[k(p, "B")]; print(f"  {'速' if x < 0 else '遅'} {p}: {a['time']:.1f} ({a['status']}) → {b['time']:.1f} ({b['status']})  比 {math.exp(x):.2f}")
                if x >= math.log(1.3) or (ok(k(p, "A")) and not ok(k(p, "B"))): cand.append((p, th, s))
for a, b, n in (("x1", "q1", "P58"),):
    for th in (4, 1):
        if (a, th) in L and (b, th) in L: print(f"\n{n} {th}T 2 つの並びの平均:", boot([(L[a, th][p] + L[b, th][p]) / 2 for p in L[a, th] if p in L[b, th]]))
print("\n== 後退の候補", cand); print("== 読んだ .so", Counter((k[3], r.get("so")) for k, r in R.items())); print("== 答えの誤り・異常終了", len(W))
for k, w, r in W: print(" ", *k, r["status"], "; ".join(w))
