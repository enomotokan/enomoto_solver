"""前処理の段ごとの「CPU 秒 ÷ 手間の秒」の前後の表 (tickpre.md): python3 ratio_table.py <前の jsonl,...> <後の jsonl,...>
scan.py (analysis/tickscan_20261224) の結果を読む。主の求解とサブ MIP (`s:`) の段を合わせる。全体の比 (Σ CPU / Σ 手間) と、
CPU 0.05 秒以上の (問題, 主・サブ) ごとの比の中央値・幾何平均・範囲。後の腕は道筋が変わりうるので、問題ごとの値は別々に数える。"""
import json, statistics, sys

STAGES = ["probe", "reduce", "sym", "clqext", "build", "coef_merge", "hnfpre", "qprobe", "prelcg"]


def load(files):
    t = {s: [] for s in STAGES}
    for f in files.split(","):
        for l in open(f):
            r = json.loads(l)
            for k, v in (r["tk"] or {}).items():
                s = k[2:] if k.startswith("s:") else k
                if s in t:
                    t[s].append((r["problem"] + (" (s)" if k.startswith("s:") else ""), v[1], v[2]))
    return t


def summ(xs):
    c = sum(x[1] for x in xs); t = sum(x[2] for x in xs)
    rat = [x[1] / x[2] for x in xs if x[1] >= 0.05 and x[2] > 0]
    zero = sum(1 for x in xs if x[1] >= 0.05 and x[2] <= 0)
    tot = f"{c / t:.2f}" if t > 0 else "手間 0"
    if not rat:
        return f"{c:.1f} 秒 / {t:.1f} 秒 | {tot} | — (手間 0 が {zero} 件)"
    z = f"、手間 0 が {zero} 件" if zero else ""
    return f"{c:.1f} 秒 / {t:.1f} 秒 | {tot} | {statistics.median(rat):.2f}・{statistics.geometric_mean(rat):.2f} ({min(rat):.2f}〜{max(rat):.2f}、{len(rat)} 件{z})"


a, b = load(sys.argv[1]), load(sys.argv[2])
print("| 段 | 前: CPU / 手間 | 前: 全体の比 | 前: 中央値・幾何平均 (範囲) | 後: CPU / 手間 | 後: 全体の比 | 後: 中央値・幾何平均 (範囲) |")
print("|---|---|---|---|---|---|---|")
for s in STAGES:
    print(f"| {s} | {summ(a[s])} | {summ(b[s])} |")
allc = lambda t: (sum(x[1] for s in STAGES for x in t[s]), sum(x[2] for s in STAGES for x in t[s]))
(c0, t0), (c1, t1) = allc(a), allc(b)
print(f"\n表の段の合計: 前 CPU {c0:.1f} 秒 / 手間 {t0:.1f} 秒 (比 {c0 / t0:.2f})、後 CPU {c1:.1f} 秒 / 手間 {t1:.1f} 秒 (比 {c1 / t1:.2f})")
