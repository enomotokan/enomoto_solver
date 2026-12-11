"""集計: python analysis/knowbc_20261211/summ.py
- 組ごと (p58 の 1T・4T、lcgproof の 4T) に、腕 X (b・c・bc) と base を比べる。
- 解けた数 (status optimal)。(秒+1) の幾何平均の比 X/base (シフト 1 秒の幾何平均の比。時間切れは上限の秒で数える)。区間は問題を単位にしたブートストラップ (2000 回、95%)。
- 「仕組みが効いた回」だけの比: 腕 X の回で、読み手 b が境界を締めたか組を入れた (`KNOWREAD b: ... N bounds tightened ..., M conflict pairs` の N+M > 0)、
  または読み手 c が新しい辺を入れた (`KNOWREAD c: ... K new edges` の K > 0) 回の (問題, 種) だけで、同じ比を出す。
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

RB = re.compile(r"KNOWREAD b: restart problem: (\d+) bounds tightened from K1, (\d+) conflict pairs from K2")
RC = re.compile(r"KNOWREAD c: clique graph from .* (\d+) new edges\)")


def acted(res, arm):
    """読み手が実際に効いたか (b: 境界を締めたか組を入れた、c: 新しい辺を入れた)"""
    ls = res.get("know_lines", [])
    hb = any(int(m.group(1)) + int(m.group(2)) > 0 for l in ls for m in [RB.search(l)] if m)
    hc = any(int(m.group(1)) > 0 for l in ls for m in [RC.search(l)] if m)
    return ("b" in arm and hb) or ("c" in arm and hc)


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
            if only_acted and not acted(x, arm): continue
            n += 1
            sv["base"] += d.get("status") == "optimal"; sv[arm] += x.get("status") == "optimal"
            lr.append(math.log(t(x, tl) / t(d, tl)))
        if lr: per[p] = sum(lr) / len(lr)
    if not per:
        print(f"[{label}] {arm}/base{' (効いた回だけ)' if only_acted else ''}: 該当なし"); return
    ps = list(per); g = math.exp(sum(per.values()) / len(ps))
    rng = random.Random(1); bs = sorted(math.exp(sum(per[rng.choice(ps)] for _ in ps) / len(ps)) for _ in range(2000))
    print(f"[{label}] {arm}/base{' (効いた回だけ)' if only_acted else ''}  問題 {len(ps)}・組 {n}  解けた base {sv['base']} / {arm} {sv[arm]}  比 {g:.3f} [{bs[50]:.3f}, {bs[1949]:.3f}]")
    if not only_acted:
        srt = sorted(per.items(), key=lambda kv: kv[1])
        print("  速くなる:", ", ".join(f"{p} {math.exp(v):.2f}" for p, v in srt[:5]))
        print("  遅くなる:", ", ".join(f"{p} {math.exp(v):.2f}" for p, v in srt[::-1][:5]))
    else:
        print("  効いた問題:", ", ".join(f"{p} {math.exp(v):.2f}" for p, v in sorted(per.items(), key=lambda kv: kv[1])))


for th, tl, seeds, label in [(1, 60, [1, 2, 3], "P58 1T 60 秒"), (4, 60, [1, 2, 3], "P58 4T 60 秒"), (4, 300, [1, 2], "lcgproof 4T 300 秒")]:
    print()
    for arm in ("b", "c", "bc"):
        comp(arm, th, tl, seeds, label)
        comp(arm, th, tl, seeds, label, only_acted=True)
