"""ts_*.jsonl の集計: 段ごとの 秒 ÷ tick (正味) と問題による散らばり。python3 ana_ts.py 結果.jsonl ... [--by 段]"""
import json, math, statistics as st, sys
a = sys.argv[1:]; by = None
if "--by" in a:
    i = a.index("--by"); by = a[i + 1]; del a[i:i + 2]
R = {}
for f in a:
    for l in open(f):
        r = json.loads(l)
        if r["tk"]:
            R[r["problem"]] = r
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
IPM = 16.6  # 内点法の手間は HEUR の重み


def tick(k, v):
    """手間の秒。内点法の段は、数えの口 (ipm_work) が閉じていても出る診断の数で見る"""
    return v[2] + (IPM * v[5][9] * 1e-9 if k.split(":")[-1].startswith("ipm") else 0.0)


if by:
    print(f"段 {by}: 問題ごと (CPU 秒 0.2 以上、比の大きい順)\n\n| 問題 | 回数 | CPU 秒 | 手間の秒 | 秒 ÷ tick | 反復 | µs/反復 | 手間の内訳 (lp / lpit / lu / lum、秒) |\n|---|---|---|---|---|---|---|---|")
    rows = []
    for p, r in R.items():
        v = r["tk"].get(by)
        if v and v[1] >= 0.2:
            t = tick(by, v); x = v[5]
            rows.append((v[1] / t if t > 0 else math.inf, p, v, t, x))
    for q, p, v, t, x in sorted(rows, key=lambda e: -e[0]):
        print(f"| {p} | {v[0]:.0f} | {v[1]:.1f} | {t:.1f} | {q:.2f} | {x[6]:.0f} | {1e6 * v[1] / x[6] if x[6] else 0:.0f} | {' / '.join(f'{W[k] * x[k] * 1e-9:.2f}' for k in (0, 6, 7, 8))} |")
    sys.exit()
T = {}
for p, r in R.items():
    for k, v in r["tk"].items():
        T.setdefault(k, []).append((p, v[0], v[1], tick(k, v)))
print(f"問題 {len(R)}\n\n| 段 | 問題 | CPU 秒 | 手間の秒 | 秒 ÷ tick (合計) | 問題ごとの 最小 / 中央 / 最大 | ずれの大きい問題 (秒 ÷ tick、CPU 秒) |\n|---|---|---|---|---|---|---|")
for k, e in sorted(T.items(), key=lambda e: -sum(x[2] for x in e[1])):
    c, t = sum(x[2] for x in e), sum(x[3] for x in e)
    if c < 3:
        continue
    big = [(x[2] / x[3] if x[3] > 1e-3 else math.inf, x[0], x[2]) for x in e if x[2] >= 0.2]
    qs = sorted(b[0] for b in big) or [math.nan]
    top = sorted((b for b in big if b[0] > 1.5), key=lambda b: -(b[2] - b[2] / b[0]))[:4]
    print(f"| {k} | {len(big)} | {c:.1f} | {t:.1f} | {c / t if t > 1e-3 else math.inf:.2f} | {qs[0]:.2f} / {st.median(qs):.2f} / {qs[-1]:.2f} | {', '.join(f'{b[1]} ({b[0]:.1f}、{b[2]:.0f})' for b in top)} |")
