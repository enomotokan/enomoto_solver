"""比べの集計 (汎用): python summ_arm.py <結果の jsonl> <腕> <1|4> [種]。解けた数・時間の幾何平均の比 (1〜60 秒に丸め、腕 / def)、木に入る時刻の比、根の下界の比べ"""
import json, math, sys
from pathlib import Path
f, arm, th = sys.argv[1], sys.argv[2], sys.argv[3]
seed = sys.argv[4] if len(sys.argv) > 4 else None
rows = [r for r in map(json.loads, (Path(__file__).parent / f).read_text().splitlines()) if r["threads"] == th and (seed is None or r.get("seed", "1") == seed)]
by = {}
for r in rows:
    by.setdefault((r["problem"], r.get("seed", "1")), {})[r["cfg"]] = r["result"]
ok = lambda x: x and x.get("status") in ("optimal", "infeasible")
t = lambda x: min(60.0, max(1.0, x.get("time") or 60.0)) if ok(x) else 60.0
ps = [k for k, d in by.items() if "def" in d and arm in d]
if not ps:
    sys.exit("no rows")
g = math.exp(sum(math.log(t(by[k][arm]) / t(by[k]["def"])) for k in ps) / len(ps))
print(f"{th}T{'' if seed is None else ' seed ' + seed}: 組 {len(ps)}、解けた def {sum(ok(by[k]['def']) for k in ps)} / {arm} {sum(ok(by[k][arm]) for k in ps)}、時間の幾何平均 {arm}/def {g:.3f}")
big = sorted(((t(by[k][arm]) / t(by[k]["def"]), k) for k in ps), reverse=True)
print(f"  {arm} が遅い:", ", ".join(f"{k[0]}/{k[1]} {t(by[k]['def']):.1f}→{t(by[k][arm]):.1f}" for r, k in big[:8] if r > 1.3))
print(f"  {arm} が速い:", ", ".join(f"{k[0]}/{k[1]} {t(by[k]['def']):.1f}→{t(by[k][arm]):.1f}" for r, k in big[::-1][:8] if r < 0.77))
ts = [(by[k][arm].get("tree_start"), by[k]["def"].get("tree_start"), k) for k in ps]
ts = [(a, b, k) for a, b, k in ts if a and b]
if ts:
    rr = [a / b for a, b, k in ts]
    print(f"  木に入る時刻 {arm}/def ({len(ts)} 組): <0.9 {sum(r < 0.9 for r in rr)}、0.9〜1.1 {sum(0.9 <= r <= 1.1 for r in rr)}、1.1〜1.5 {sum(1.1 < r <= 1.5 for r in rr)}、>1.5 {sum(r > 1.5 for r in rr)}、幾何平均 {math.exp(sum(math.log(r) for r in rr) / len(rr)):.3f}")
    print("    延びた:", ", ".join(f"{k[0]} {b:.1f}→{a:.1f}" for a, b, k in sorted(ts, key=lambda x: -x[0] / x[1])[:6] if a / b > 1.3))
