"""res_cmp.jsonl の集計: python summ.py <1|4>。解けた数と、時間の幾何平均の比 (1〜60 秒に丸め) を def に対して出す"""
import json, math, sys
from pathlib import Path
th = sys.argv[1] if len(sys.argv) > 1 else "1"
rows = [r for r in map(json.loads, (Path(__file__).parent / __import__("os").environ.get("OUT", "res_cmp.jsonl")).read_text().splitlines()) if r["threads"] == th]
by = {}
for r in rows:
    by.setdefault(r["problem"], {})[r["cfg"]] = r["result"]
ok = lambda x: x and x.get("status") in ("optimal", "infeasible")
t = lambda x: min(60.0, max(1.0, x.get("time") or 60.0)) if ok(x) else 60.0
for c in ("nolub", "lcgf"):
    ps = [p for p, d in by.items() if "def" in d and c in d]
    if not ps:
        continue
    g = math.exp(sum(math.log(t(by[p][c]) / t(by[p]["def"])) for p in ps) / len(ps))
    print(f"{c}: 問 {len(ps)}、解けた def {sum(ok(by[p]['def']) for p in ps)} / {c} {sum(ok(by[p][c]) for p in ps)}、時間の幾何平均 {c}/def {g:.3f}")
    big = sorted(((t(by[p][c]) / t(by[p]["def"]), p) for p in ps), reverse=True)
    print("  " + c + " が遅い:", ", ".join(f"{p} {t(by[p]['def']):.1f}→{t(by[p][c]):.1f}" for r, p in big[:6] if r > 1.3))
    print("  " + c + " が速い:", ", ".join(f"{p} {t(by[p]['def']):.1f}→{t(by[p][c]):.1f}" for r, p in big[::-1][:6] if r < 0.77))
