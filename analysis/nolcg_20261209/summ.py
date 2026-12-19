"""集計: python analysis/nolcg_20261209/summ.py
- 組ごと (p58 の 1T・4T、lcgproof の 4T、p58x の 4T 種 1) に、腕 X と def を比べる。
- 解けた数 (status optimal)。(秒+1) の幾何平均の比 X/def。時間切れは上限の秒で数える。区間は問題を単位にしたブートストラップ (2000 回、95%)。
- 大きく勝つ・負ける問題: 問題ごとの (秒+1) の比 (種で幾何平均) の上下 5 問。
- 誤答: 同じ問題で optimal どうしの目的値が食い違うもの (相対 1e-6)。"""
import json, math, random
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for f in sorted(D.glob("res_s*.jsonl")) for l in f.read_text().splitlines() if l.strip()]
R = {}
for r in rows: R[(r["problem"], r["arm"], r["threads"], r["tl"], r["seed"])] = r["result"]

opt = defaultdict(dict)
for (p, a, th, tl, s), res in R.items():
    if res.get("status") == "optimal": opt[p][(a, th, tl, s)] = res["objective"]
for p, d in opt.items():
    v = list(d.values())
    if max(v) - min(v) > 1e-6 * max(1, abs(max(v))): print("誤答?", p, d)
crash = [(k, v.get("status")) for k, v in R.items() if v.get("status") not in ("optimal", "time_limit", "infeasible")]
print("crash 等:", crash)


def t(res, tl):
    return (res.get("time") if res.get("status") in ("optimal", "infeasible") else tl) + 1


def comp(arm, th, tl, seeds, label):
    probs = sorted({p for (p, a, th2, tl2, s) in R if a == arm and th2 == th and tl2 == tl})
    per = {}; sv = {"def": 0, arm: 0}; n = 0
    for p in probs:
        lr = []
        for s in seeds:
            x, d = R.get((p, arm, th, tl, s)), R.get((p, "def", th, tl, s))
            if not x or not d: continue
            n += 1
            sv["def"] += d.get("status") == "optimal"; sv[arm] += x.get("status") == "optimal"
            lr.append(math.log(t(x, tl) / t(d, tl)))
        if lr: per[p] = sum(lr) / len(lr)
    if not per: return
    ps = list(per); g = math.exp(sum(per.values()) / len(ps))
    rng = random.Random(1); bs = sorted(math.exp(sum(per[rng.choice(ps)] for _ in ps) / len(ps)) for _ in range(2000))
    print(f"\n[{label}] {arm}/def  問題 {len(ps)}・組 {n}  解けた def {sv['def']} / {arm} {sv[arm]}  幾何平均比 {g:.3f} [{bs[50]:.3f}, {bs[1949]:.3f}]")
    srt = sorted(per.items(), key=lambda kv: kv[1])
    print("  速くなる:", ", ".join(f"{p} {math.exp(v):.2f}" for p, v in srt[:5]))
    print("  遅くなる:", ", ".join(f"{p} {math.exp(v):.2f}" for p, v in srt[::-1][:5]))


comp("nolcg", 1, 60, [1, 2], "P58 1T 60 秒")
comp("nolcg", 4, 60, [1, 2], "P58 4T 60 秒")
comp("nolcg", 4, 300, [1, 2], "lcgproof 4T 300 秒")
for a in ("nolin", "nothr", "nolcg"):
    comp(a, 4, 60, [1], "P58 4T 種 1")
