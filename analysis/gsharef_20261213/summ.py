"""集計: python analysis/gsharef_20261213/summ.py (手本は analysis/globalshare_20261213/summ.py)
- 組ごと (p58 の 4T 60 秒、lcgproof の 4T 300 秒、種 1・2・3) に、腕 gsf と base を比べる。
- 解けた数 (status optimal・infeasible)。(秒+1) の幾何平均の比 gsf/base (時間切れは上限の秒で数える)。区間は問題を単位にしたブートストラップ (2000 回、95%)。
- 「効いた回」だけの比: gsf の回で `MIP: GSHARE f: ... columns narrowed N` の N > 0 (大域的な境界を引き取って FJ の範囲が狭まった) の (問題, 種)。
  さらに狭めた範囲の FJ が解を良くした (`improvements M` の M > 0) 回だけの比も出す。
- 答えの食い違い: 同じ問題で optimal どうしの目的値の食い違い (相対 1e-6)、ある回の下界が別の回の最適値を越える交差、infeasible と解ありの食い違い。"""
import json, math, random, re
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for f in sorted(D.glob("res_s*.jsonl")) for l in f.read_text().splitlines() if l.strip()]
R = {}
for r in rows:
    R[(r["problem"], r["arm"], r["threads"], r["tl"], r["seed"])] = r["result"]
print(f"行 {len(rows)}、版 {sorted({r['src'] for r in rows})}")

# 答えの食い違い
byp = defaultdict(list)
for (p, a, th, tl, s), res in R.items():
    byp[p].append(((a, th, tl, s), res))
bad = 0
for p, lst in byp.items():
    opts = [(k, r["objective"]) for k, r in lst if r.get("status") == "optimal" and r.get("objective") is not None]
    if opts:
        v = [o for _, o in opts]
        if max(v) - min(v) > 1e-6 * max(1, abs(max(v))):
            bad += 1; print("食い違い (最適値):", p, opts)
        z = v[0]
        # 向き: 最適の回の下界と目的値から (下界 <= 目的値なら最小化)
        mins = [r.get("bound") <= r.get("objective") + 1e-9 * max(1, abs(r.get("objective"))) for _, r in lst if r.get("status") == "optimal" and r.get("bound") is not None]
        is_min = not mins or all(mins)
        for k, r in lst:
            b = r.get("bound")
            if b is None or not math.isfinite(b): continue
            tol = 1e-6 * max(1, abs(z))
            if (is_min and b > z + tol) or (not is_min and b < z - tol):
                bad += 1; print("食い違い (下界の交差):", p, k, b, "最適値", z)
        for k, r in lst:
            if r.get("status") == "infeasible":
                bad += 1; print("食い違い (解ありと infeasible):", p, k)
print("答えの食い違い:", bad)
crash = [(k, v.get("status")) for k, v in R.items() if v.get("status") not in ("optimal", "time_limit", "infeasible")]
print("crash 等:", crash)

RX = re.compile(r"GSHARE f: .*columns narrowed (\d+), FJ runs on the narrowed box \d+ \(improvements (\d+)\)")


def acted(res, arm, k=0):
    """GSHARE f が効いたか (k=0: 範囲が狭まった、k=1: 狭めた範囲の FJ が解を良くした)"""
    return any(int(m.group(1 + k)) > 0 for l in res.get("share_lines", []) for m in [RX.search(l)] if m)


def t(res, tl):
    return (res.get("time") if res.get("status") in ("optimal", "infeasible") else tl) + 1


def comp(arm, th, tl, seeds, label, only_acted=False):
    probs = sorted({p for (p, a, th2, tl2, s) in R if a == arm and th2 == th and tl2 == tl})
    per = {}; sv = {"base": 0, arm: 0}; n = 0
    for p in probs:
        lr = []
        for s in seeds:
            x, d = R.get((p, arm, th, tl, s)), R.get((p, "base", th, tl, s))
            if not x or not d: continue
            if only_acted and not acted(x, arm, only_acted - 1): continue
            n += 1
            sv["base"] += d.get("status") in ("optimal", "infeasible"); sv[arm] += x.get("status") in ("optimal", "infeasible")
            lr.append(math.log(t(x, tl) / t(d, tl)))
        if lr: per[p] = sum(lr) / len(lr)
    if not per:
        print(f"[{label}] {arm}/base{['', ' (狭まった回だけ)', ' (狭めた FJ が良くした回だけ)'][only_acted]}: 該当なし"); return
    ps = list(per); g = math.exp(sum(per.values()) / len(ps))
    rng = random.Random(1); bs = sorted(math.exp(sum(per[rng.choice(ps)] for _ in ps) / len(ps)) for _ in range(2000))
    print(f"[{label}] {arm}/base{['', ' (狭まった回だけ)', ' (狭めた FJ が良くした回だけ)'][only_acted]}  問題 {len(ps)}・組 {n}  解けた base {sv['base']} / {arm} {sv[arm]}  比 {g:.3f} [{bs[50]:.3f}, {bs[1949]:.3f}]")
    if not only_acted:
        srt = sorted(per.items(), key=lambda kv: kv[1])
        print("  速くなる:", ", ".join(f"{p} {math.exp(v):.2f}" for p, v in srt[:5]))
        print("  遅くなる:", ", ".join(f"{p} {math.exp(v):.2f}" for p, v in srt[::-1][:5]))
    else:
        print("  効いた問題:", ", ".join(f"{p} {math.exp(v):.2f}" for p, v in sorted(per.items(), key=lambda kv: kv[1])))


for th, tl, seeds, label in [(4, 60, [1, 2, 3], "P58 4T 60 秒"), (4, 300, [1, 2, 3], "lcgproof 4T 300 秒")]:
    print()
    for k in (0, 1, 2):
        comp("gsf", th, tl, seeds, label, only_acted=k)
