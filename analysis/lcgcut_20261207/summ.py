"""res.jsonl の表: python analysis/lcgcut_20261207/summ.py
- 秒: 解き終えた秒 (上限 300 で切る)。証明の秒 = 秒 − 最後の暫定解の改善の時刻 (result.trace の最後)。
- 遅れ: LCGTHREAD の行の lim_delays (木の暫定解から LCG が締まった打ち切り値を使い始めるまでの数)・lim_delay_avg・lim_delay_max (秒)。
- ずらした (+10 秒) 幾何平均の比 new / old。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
rs = [json.loads(l) for l in open(D / "res.jsonl") if l.strip()]
by = {(r["problem"], r["seed"], r["cfg"]): r for r in rs}
probs = list(dict.fromkeys(r["problem"] for r in rs))
def info(r):
    x = r["result"]; st = x.get("status"); T = min(x.get("time") or 300, 300)
    tr = x.get("trace") or []; last = tr[-1][0] if tr else None
    l = x.get("lcg") or {}
    return st, T, last, l
print("| 問題 | 種 | 直す前: 状態・秒・証明の秒 | 直した後: 状態・秒・証明の秒 | 遅れ 前: 数・平均・最大 (秒) | 遅れ 後: 数・平均・最大 (秒) | 閉じた (前/後) |")
print("|---|---|---|---|---|---|---|")
ratios = []; pr = []; dl = {"old": [], "new": []}
for p in probs:
    for sd in (1, 2):
        a, b = by.get((p, sd, "old")), by.get((p, sd, "new"))
        if not a or not b: continue
        ia, ib = info(a), info(b)
        def f(i):
            st, T, last, _ = i
            pf = f"{T - last:.1f}" if last is not None and st in ("optimal", "infeasible") else "-"
            return f"{'opt' if st == 'optimal' else st} {T:.1f} {pf}"
        def g(i):
            l = i[3]
            return f"{l.get('lim_delays', '-')}・{l.get('lim_delay_avg', 0):.4f}・{l.get('lim_delay_max', 0):.4f}" if l else "-"
        for k, i in (("old", ia), ("new", ib)):
            if i[3] and i[3].get("lim_delays"): dl[k].append((i[3]["lim_delays"], i[3]["lim_delay_avg"], i[3]["lim_delay_max"]))
        print(f"| {p} | {sd} | {f(ia)} | {f(ib)} | {g(ia)} | {g(ib)} | {(ia[3] or {}).get('closed_at')}/{(ib[3] or {}).get('closed_at')} |")
        ratios.append(math.log((ib[1] + 10) / (ia[1] + 10)))
        if ia[2] is not None and ib[2] is not None and ia[0] in ("optimal", "infeasible") and ib[0] in ("optimal", "infeasible"):
            pr.append(math.log((ib[1] - ib[2] + 10) / (ia[1] - ia[2] + 10)))
print()
print(f"- 秒のずらした幾何平均の比 (後/前): {math.exp(sum(ratios) / len(ratios)):.3f} ({len(ratios)} 組)")
print(f"- 証明の秒のずらした幾何平均の比 (後/前、両方解けた組): {math.exp(sum(pr) / len(pr)):.3f} ({len(pr)} 組)")
for k in ("old", "new"):
    v = dl[k]; n = sum(a for a, _, _ in v)
    avg = sum(a * b for a, b, _ in v) / n if n else 0
    print(f"- 遅れ ({k}): 数 {n}、平均 {avg:.4f} 秒、最大 {max((c for _, _, c in v), default=0):.4f} 秒")
for k in ("old", "new"):
    print(f"- 解けた数 ({k}):", sum(by[(p, s, k)]["result"].get("status") in ("optimal", "infeasible") for p in probs for s in (1, 2) if (p, s, k) in by))
