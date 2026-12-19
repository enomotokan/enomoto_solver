"""LCGBANK の P での比べ (analysis/lcg_20261202 25 節) の集計: python summ.py

res_s*.jsonl を読み、1 スレッド・4 スレッドごとに def・p・pi の解けた数・SGM と、def 対 p / pi の対の比べ (benchlib.report) を出す。
暫定解の質は最良の既知値との相対のずれ (benchlib.rel_gap) を時間切れの回で比べる。勝ち負けは同じ (問題, 種) の回の時間 (60 秒で切る) が 5% 超ちがうものを数える。
"""
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parents[1]))
import benchlib as bl  # noqa: E402

rows = bl.load(sorted(D.glob("res_s*.jsonl")))
print(f"行 {len(rows)}")
for th in ("t1", "t4"):
    sub = [dict(r, cfg=r["cfg"][:-3]) for r in rows if r["cfg"].endswith("_" + th)]
    R = bl.table(sub)
    best = bl.best_known(R)
    keys = sorted(k for k in R if all(c in R[k] for c in ("def", "p", "pi")))
    print(f"\n==== {th}: (問題, 種) {len(keys)}")
    for c in ("def", "p", "pi"):
        xs = [R[k][c] for k in keys]
        tl = [x for x in xs if not bl.ok(x)]
        gaps = [bl.rel_gap(x.get("objective"), best.get(k[0])) for x, k in zip(xs, keys) if not bl.ok(x)]
        gaps = [g for g in gaps if g is not None]
        nosol = sum(1 for x in tl if x.get("objective") is None)
        print(f"  {c:3s}: 解けた {sum(bl.ok(x) for x in xs)}  SGM {bl.sgm([bl.t(x) for x in xs]):.2f}  "
              f"時間切れ {len(tl)} (解なし {nosol}、最良既知とのずれの平均 {sum(gaps) / max(1, len(gaps)):.4f})")
    for B in ("p", "pi"):
        bl.report(R, "def", B, keys, noise=bl.load_noise(), label=f"{th} {B}", show_root=False)
        w = l = 0
        wl = []
        for k in keys:
            a, b = bl.t(R[k]["def"]), bl.t(R[k][B])
            if b < a / 1.05:
                w += 1; wl.append((k, a, b))
            elif b > a * 1.05:
                l += 1; wl.append((k, a, b))
        # 時間切れどうしの暫定解の比べ
        gb = gw = 0
        for k in keys:
            if not bl.ok(R[k]["def"]) and not bl.ok(R[k][B]):
                ga = bl.rel_gap(R[k]["def"].get("objective"), best.get(k[0]))
                gx = bl.rel_gap(R[k][B].get("objective"), best.get(k[0]))
                ga = 1.0 if ga is None else ga
                gx = 1.0 if gx is None else gx
                if gx < ga - 1e-9:
                    gb += 1
                elif gx > ga + 1e-9:
                    gw += 1
        print(f"  勝ち負け (5% 超): {B} が速い {w}・遅い {l}   時間切れどうしの暫定解: {B} が良い {gb}・悪い {gw}")
        for (p, s), a, b in sorted(wl, key=lambda z: (z[2] + 10) / (z[1] + 10)):
            if abs((b + 10) / (a + 10) - 1) > 0.15:
                print(f"    {p} 種{s}: def {a:.1f} → {B} {b:.1f}")
