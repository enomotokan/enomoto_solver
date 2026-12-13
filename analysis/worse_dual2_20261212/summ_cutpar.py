"""res_cutpar.jsonl の集計: python summ_cutpar.py <1|4>。解けた数・時間の幾何平均の比 (1〜60 秒に丸め、cutpar / def)、木に入る時刻の比の分布と大きく延びた問題"""
import json, math, sys
from pathlib import Path
th = sys.argv[1] if len(sys.argv) > 1 else "1"
rows = [r for r in map(json.loads, (Path(__file__).parent / "res_cutpar.jsonl").read_text().splitlines()) if r["threads"] == th]
by = {}
for r in rows:
    by.setdefault(r["problem"], {})[r["cfg"]] = r["result"]
ok = lambda x: x and x.get("status") in ("optimal", "infeasible")
t = lambda x: min(60.0, max(1.0, x.get("time") or 60.0)) if ok(x) else 60.0
ps = [p for p, d in by.items() if "def" in d and "cutpar" in d]
g = math.exp(sum(math.log(t(by[p]["cutpar"]) / t(by[p]["def"])) for p in ps) / len(ps))
print(f"{th}T: 問 {len(ps)}、解けた def {sum(ok(by[p]['def']) for p in ps)} / cutpar {sum(ok(by[p]['cutpar']) for p in ps)}、時間の幾何平均 cutpar/def {g:.3f}")
big = sorted(((t(by[p]["cutpar"]) / t(by[p]["def"]), p) for p in ps), reverse=True)
print("  cutpar が遅い:", ", ".join(f"{p} {t(by[p]['def']):.1f}→{t(by[p]['cutpar']):.1f}" for r, p in big[:8] if r > 1.3))
print("  cutpar が速い:", ", ".join(f"{p} {t(by[p]['def']):.1f}→{t(by[p]['cutpar']):.1f}" for r, p in big[::-1][:8] if r < 0.77))
ts = [(by[p]["cutpar"].get("tree_start"), by[p]["def"].get("tree_start"), p) for p in ps]
ts = [(a, b, p) for a, b, p in ts if a is not None and b is not None and b > 0]
ratios = sorted(a / b for a, b, p in ts)
bins = [("<0.9", lambda r: r < 0.9), ("0.9〜1.1", lambda r: 0.9 <= r <= 1.1), ("1.1〜1.5", lambda r: 1.1 < r <= 1.5), (">1.5", lambda r: r > 1.5)]
print(f"  木に入る時刻 cutpar/def (両方で木に入った {len(ts)} 問): " + "、".join(f"{n} {sum(f(r) for r in ratios)}" for n, f in bins))
if ratios:
    print(f"  幾何平均 {math.exp(sum(math.log(r) for r in ratios) / len(ratios)):.3f}")
for a, b, p in sorted(ts, key=lambda x: -x[0] / x[1])[:8]:
    if a / b > 1.1:
        print(f"    延びた: {p} {b:.1f} → {a:.1f} 秒")
