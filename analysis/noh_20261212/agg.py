"""res.jsonl の集計: python analysis/noh_20261212/agg.py
(組, スレッド) ごとに、(問題, 種) の対の時間の比 noH/def の幾何平均と 95% 区間 (log の比の t 区間)、解けた数、大きく動いた問題を出す。
時間は解けなかった回を上限とし、[1 秒, 上限] に丸める。解けたは optimal か infeasible。"""
import json, math, statistics
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
rows = [json.loads(l) for l in (D / "res.jsonl").read_text().splitlines()]
T975 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 15: 2.13, 20: 2.09, 30: 2.04, 60: 2.00, 120: 1.98}


def tq(df):
    return T975[max(k for k in T975 if k <= df)] if df < 1000 else 1.96


def solved(r):
    return r["result"]["status"] in ("optimal", "infeasible")


def tm(r):
    t = r["result"]["time"] if solved(r) and r["result"]["time"] is not None else r["tl"]
    return min(max(t, 1.0), r["tl"])


by = {(r["set"], r["threads"], r["problem"], r["seed"], r["arm"]): r for r in rows}
bad = [r for r in rows if r["result"]["status"] not in ("optimal", "infeasible", "time_limit")]
for (st, th) in sorted({(r["set"], r["threads"]) for r in rows}):
    pairs = [(k[2], k[3], by[k], by[k[:4] + ("noH",)]) for k in by if k[0] == st and k[1] == th and k[4] == "def" and k[:4] + ("noH",) in by]
    lr = [math.log(tm(n) / tm(d)) for _, _, d, n in pairs]
    m = statistics.mean(lr); se = statistics.stdev(lr) / math.sqrt(len(lr)) if len(lr) > 1 else float("nan")
    h = tq(len(lr) - 1) * se
    print(f"## {st} {th}T: 対 {len(pairs)}、比 noH/def の幾何平均 {math.exp(m):.3f} (95% 区間 {math.exp(m - h):.3f}〜{math.exp(m + h):.3f})、"
          f"解けた数 def {sum(solved(d) for *_, d, _ in pairs)} / noH {sum(solved(n) for *_, n in pairs)}")
    pp = defaultdict(list)
    for p, sd, d, n in pairs:
        pp[p].append((sd, d, n))
    mv = []
    for p, v in pp.items():
        g = math.exp(statistics.mean(math.log(tm(n) / tm(d)) for _, d, n in v))
        if g >= 1.5 or g <= 1 / 1.5:
            mv.append((g, p, v))
    for g, p, v in sorted(mv):
        s = ", ".join(f"s{sd} {tm(d):.1f}{'' if solved(d) else '(t)'}→{tm(n):.1f}{'' if solved(n) else '(t)'}" for sd, d, n in sorted(v, key=lambda x: x[0]))
        print(f"- {p}: {g:.2f} ({s})")
    # 目的値の食い違い (両方解けた回)
    for p, sd, d, n in pairs:
        if d["result"]["status"] == n["result"]["status"] == "optimal":
            a, b = d["result"]["objective"], n["result"]["objective"]
            if abs(a - b) > 1e-6 * max(1, abs(a)):
                print(f"  !! 目的値の食い違い {p} s{sd}: def {a} noH {b}")
        elif solved(d) and solved(n) and d["result"]["status"] != n["result"]["status"]:
            print(f"  !! 状態の食い違い {p} s{sd}: def {d['result']['status']} noH {n['result']['status']}")
print("crash などの行:", [(r["problem"], r["arm"], r["threads"], r["seed"], r["result"]["status"]) for r in bad])
