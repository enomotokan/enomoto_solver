"""Φ の段 1 の集計 (README.md 6 節)。python3 phi_ana.py [res_phi1.jsonl]

追跡 logs/<問題>_<腕>_s<種>_t1.trace.gz の 1 行 = 1 回の潜り:
  ticks_end arm(0 兄弟/1 待ち行列) 始めの深さ 手間 減り 閉じた 下界の伸び 打ち切り値の低下 減り(重み1) 打ち切り値 大域の下界
出すもの (問題ごと、def と r):
- 腕ごとの ΔΦ/手間 と内訳 (閉じた・下界の伸び・打ち切り値の低下)、打ち切り値の低下のあった回の数と、低下の合計に占める腕ごとの割合。
- 重み 0.5^深さ と 重み 1 で、どちらの腕が上か (順位が変わるか)。
- 時期: 回の列を手間で 4 等分し、各区間でどちらの腕の ΔΦ/手間 が上か。
- 同じ始めの深さの帯 (8) で両腕がある帯のうち、待ち行列が上の帯の数 / 両腕のある帯の数 (深さだけで勝つかを見る)。
- 確かめ (r だけ): 手間で 20 区間に分け、各区間で「直前までの ΔΦ/手間 が高い腕」を選んだ割合と、その区間の進み
  ((下界の伸び + 打ち切り値の低下) / 区間の始めの隔たり / 手間) の順位相関。
"""
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
RES = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_phi1.jsonl"


def load(p, a, s=1):
    f = D / "logs" / f"{p}_{a}_s{s}_t1.trace.gz"
    if not f.exists():
        return []
    out = []
    for l in gzip.open(f, "rt"):
        v = l.split()
        if len(v) < 11:
            continue
        out.append((float(v[0]), int(v[1]), int(v[2]), float(v[3]), float(v[4]), float(v[5]), float(v[6]), float(v[7]), float(v[8]), float(v[9]), float(v[10])))
    return out


def rate(rows, k, arm):
    num = sum(r[k] for r in rows if r[1] == arm)
    den = sum(r[3] for r in rows if r[1] == arm)
    return num / den if den > 0 else None


def better(x, y):
    if x is None or y is None:
        return "-"
    return "q" if y > x else "s"


def spearman(a, b):
    n = len(a)
    if n < 3:
        return None
    ra = {i: r for r, i in enumerate(sorted(range(n), key=lambda i: a[i]))}
    rb = {i: r for r, i in enumerate(sorted(range(n), key=lambda i: b[i]))}
    d2 = sum((ra[i] - rb[i]) ** 2 for i in range(n))
    return 1 - 6 * d2 / (n * (n * n - 1))


probs = []
for l in open(RES):
    r = json.loads(l)
    if r["problem"] not in probs:
        probs.append(r["problem"])
print("| 問題 | 腕 | 回 (兄弟/待ち) | ΔΦ/手間 兄弟 | 待ち行列 | 上 (0.5^d) | 上 (重み 1) | 内訳 兄弟 閉/伸/低 | 内訳 待ち 閉/伸/低 | 低下の回 兄弟/待ち | 低下の合計の待ち行列の割合 | 時期 4 区間 | 待ちが上の帯/両腕の帯 | 確かめ 相関 |")
print("|" + "---|" * 14)
for p in probs:
    for a in ("def", "r"):
        rows = load(p, a)
        if not rows:
            print(f"| {p} | {a} | (回なし) |" + " |" * 11)
            continue
        n = [sum(1 for r in rows if r[1] == k) for k in (0, 1)]
        rs, rq = rate(rows, 4, 0), rate(rows, 4, 1)
        rs1, rq1 = rate(rows, 8, 0), rate(rows, 8, 1)
        fmt = lambda x: "-" if x is None else f"{x:.2e}"
        parts = []
        for arm in (0, 1):
            tot = sum(r[4] for r in rows if r[1] == arm)
            if tot > 0:
                parts.append("/".join(f"{sum(r[k] for r in rows if r[1] == arm) / tot:.2f}" for k in (5, 6, 7)))
            else:
                parts.append("-")
        ud = [sum(1 for r in rows if r[1] == k and r[7] > 0) for k in (0, 1)]
        uds = [sum(r[7] for r in rows if r[1] == k) for k in (0, 1)]
        ushare = f"{uds[1] / sum(uds):.2f}" if sum(uds) > 0 else "-"
        # 時期: 手間の累計で 4 等分
        t0, t1 = rows[0][0] - rows[0][3], rows[-1][0]
        ph = []
        for i in range(4):
            lo, hi = t0 + (t1 - t0) * i / 4, t0 + (t1 - t0) * (i + 1) / 4
            seg = [r for r in rows if lo <= r[0] < hi or (i == 3 and r[0] == hi)]
            ph.append(better(rate(seg, 4, 0), rate(seg, 4, 1)))
        # 深さの帯
        bands = defaultdict(lambda: [[0.0, 0.0], [0.0, 0.0]])
        for r in rows:
            b = bands[min(r[2] // 8, 15)][r[1]]
            b[0] += r[4]
            b[1] += r[3]
        both = [(v[0][0] / v[0][1], v[1][0] / v[1][1]) for v in bands.values() if v[0][1] > 0 and v[1][1] > 0]
        qwin = sum(1 for x, y in both if y > x)
        # 確かめ (r)
        cor = "-"
        if a == "r" and len(rows) >= 200:
            W = 20
            segs = []
            for i in range(W):
                lo, hi = t0 + (t1 - t0) * i / W, t0 + (t1 - t0) * (i + 1) / W
                segs.append([r for r in rows if lo <= r[0] < hi or (i == W - 1 and r[0] == hi)])
            fr, pr = [], []
            for i in range(1, W):
                past = [r for s in segs[:i] for r in s]
                x, y = rate(past, 4, 0), rate(past, 4, 1)
                seg = segs[i]
                if x is None or y is None or len(seg) < 5:
                    continue
                b = 1 if y > x else 0
                f = sum(1 for r in seg if r[1] == b) / len(seg)
                gap0 = seg[0][9] - seg[0][10]
                if not (gap0 > 0):
                    continue
                dg = (seg[-1][10] - seg[0][10]) + (seg[0][9] - seg[-1][9])
                tk = seg[-1][0] - seg[0][0] + seg[0][3]
                fr.append(f)
                pr.append(dg / gap0 / max(tk, 1.0))
            c = spearman(fr, pr)
            cor = "-" if c is None else f"{c:+.2f} ({len(fr)})"
        print(f"| {p} | {a} | {n[0]}/{n[1]} | {fmt(rs)} | {fmt(rq)} | {better(rs, rq)} | {better(rs1, rq1)} | {parts[0]} | {parts[1]} | {ud[0]}/{ud[1]} | {ushare} | {''.join(ph)} | {qwin}/{len(both)} | {cor} |")
