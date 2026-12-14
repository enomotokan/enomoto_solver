"""VBLIFT の計測 (res_v1〜v3.jsonl、9 問 × def・vbl × 1T・4T × 種 1〜3、600 秒) の集計: python analysis/vblift_20261214/analyze.py
問題・スレッドごとに、種 3 つの (状態, 時間, 暫定解, 下界) を def と vbl で並べ、両方解けた時間の幾何平均・暫定解の勝ち負けを数える。"""
import glob, json, math
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in sorted(glob.glob(str(D / "res_v*.jsonl"))):
    for l in open(f):
        r = json.loads(l)
        R[(r["problem"], r["cfg"], r["seed"])] = r["result"]
probs = sorted({p for p, _, _ in R})
seeds = sorted({s for _, _, s in R})
fmt = lambda x: "-" if x is None else (f"{x:.4g}" if isinstance(x, float) else str(x))
for th in ("t1", "t4"):
    print(f"== {th}")
    win = lose = 0
    tl = []
    for p in probs:
        cells = []
        for c in ("def", "vbl"):
            v = [R.get((p, f"{c}_{th}", s), {}) for s in seeds]
            cells.append(v)
        line = []
        for c, v in zip(("def", "vbl"), cells):
            line.append(c + " " + " | ".join(f"{r.get('status','?')[:4]} {float(r.get('time') or 0):.0f}s {fmt(r.get('objective'))}/{fmt(r.get('bound'))}" for r in v))
        print(f"  {p}\n    " + "\n    ".join(line))
        for a, b in zip(*cells):
            if a.get("status") in ("optimal", "infeasible") and b.get("status") in ("optimal", "infeasible"):
                tl.append((float(a["time"]), float(b["time"])))
            elif a.get("status") == "time_limit" or b.get("status") == "time_limit":
                oa, ob = a.get("objective"), b.get("objective")
                if oa is None and ob is None:
                    continue
                if oa is None or (ob is not None and ob < oa - 1e-6 * max(1, abs(oa))):
                    win += 1
                elif ob is None or (oa is not None and oa < ob - 1e-6 * max(1, abs(oa))):
                    lose += 1
    g = lambda i: math.exp(sum(math.log(t[i] + 1) for t in tl) / max(1, len(tl))) - 1
    print(f"  両方解けた {len(tl)} 回の時間の幾何平均 def {g(0):.1f} / vbl {g(1):.1f} 秒、時間切れの暫定解 vbl の勝ち {win}・負け {lose}")
