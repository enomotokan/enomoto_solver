"""分担の偏りの確かめ: python strat.py  — 前回 (rel240f の def、rel240d の HiGHS、4T) の解けた形と (秒 + 10) の比を分担ごとに数える"""
import json, math, sys
from pathlib import Path
import plan
D = Path(__file__).resolve().parent
def cls(p, th=4):
    e, h = (plan.W.get((p, f"{c}_t{th}"), (600.0, False)) for c in ("def", "highs"))
    s = lambda x: min(x[0], 600.0) if x[1] else 600.0  # noqa: E731
    k = "EH"[h[1] and not e[1]] if e[1] != h[1] else ("両" if e[1] else "無"); return k, math.log((s(e) + 10) / (s(h) + 10)), s(e)
if __name__ == "__main__":
    S = json.loads((D / "shards.json").read_text()); print("| 分担 | 問題 | 両方解けた | E だけ | H だけ | どちらも解けず | E/H の比 (4T) | E/H の比 (1T) | 4T 元の時間 |\n|---|---|---|---|---|---|---|---|---|")
    for i, s in list(enumerate(S)) + [("全部", sum(S, []))]:
        c = [cls(p) for p in s]; n = lambda k: sum(x[0] == k for x in c); g = lambda th: math.exp(sum(cls(p, th)[1] for p in s) / len(s))  # noqa: E731
        print(f"| {i} | {len(s)} | {n('両')} | {n('E')} | {n('H')} | {n('無')} | {g(4):.3f} | {g(1):.3f} | {sum(plan.est(p, 4) for p in s):.1f} |")
