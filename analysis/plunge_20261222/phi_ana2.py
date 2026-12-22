"""Φ の重み 3 つ (0.5^深さ・1・見込み) の「後の進みの当てやすさ」を比べる (r、種 1〜3)。

使い方: python3 phi_ana2.py [res_phi2.jsonl]
記録 (logs/<問題>_r_s<種>_t1.trace.gz) の 1 行 = 1 回の潜り:
  ticks_end 腕 始めの深さ 手間 減り(0.5^d) 閉 伸 低 減り(重み 1) 打ち切り値 大域下界 δ
  そのあと見込みの重みの (log2 足す側, log2 引く側) を δ の倍率 0.5・1・2 の順に 3 組。
見込みの重みの 1 回の減り = 2^足す側 − 2^引く側 (桁が溢れるので符号つきの log2 で足す)。

- 手間で 20 区間に分け、区間 i (1 以降) で「区間 i の前までの ΔΦ/手間 が高い腕」を選んだ割合 f と、その区間の進みの順位相関を出す。
  進みの物差しは Φ を使わない 2 つ:
  A = (区間の大域下界の伸び + 打ち切り値の低下) / 区間の始めの隔たり / 手間
  B = 1 − (区間の隔たりの積分) / (区間の始めの隔たり × 区間の長さ) (隔たりの積分は記録の行の間を階段で)
- 実行全体: 同じ問題の種の間で、全体の「高い腕を選んだ割合」と結果 (解けた時間、解けなければ 300 + 最後の相対隔たり、小さいほどよい) の順位が
  そろう組 / 逆の組を数える (全問題で足す)。
- 片寄り: 全体で ΔΦ/手間 が高い腕 (s=兄弟, q=待ち行列) を種ごとに。
- 見込みの重みの δ を 0.5 倍・2 倍にしたとき、区間ごとの高い腕が 1 倍のときと同じだった割合。
"""
import gzip
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
RES = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_phi2.jsonl"
W = 20
NEG = float("-inf")


def load(p, s):
    f = D / "logs" / f"{p}_r_s{s}_t1.trace.gz"
    if not f.exists():
        return []
    out = []
    for l in gzip.open(f, "rt"):
        v = l.split()
        if len(v) < 18:
            continue
        try:
            out.append([float(x) for x in v])
        except ValueError:
            # 時間切れで途中まで書かれた最後の行
            continue
    return out


def slog_sum(terms):
    """(log2, 符号) の並びの和を (log2|和|, 符号) で返す"""
    terms = [(l, s) for l, s in terms if l != NEG]
    if not terms:
        return NEG, 0
    m = max(l for l, _ in terms)
    x = sum(s * 2.0 ** (l - m) for l, s in terms)
    if x == 0:
        return NEG, 0
    return m + math.log2(abs(x)), (1 if x > 0 else -1)


def key(v):
    """符号つき log2 を比べられる 1 つの数に (大きいほど大きい)"""
    l, s = v
    if s == 0:
        return 0.0
    return s * (1e6 + l) if l > -1e6 else 0.0


def rate(rows, arm, w):
    rs = [r for r in rows if int(r[1]) == arm]
    eff = sum(r[3] for r in rs)
    if not rs or eff <= 0:
        return None
    if w == "half":
        return sum(r[4] for r in rs) / eff
    if w == "one":
        return sum(r[8] for r in rs) / eff
    k = {"est": 14, "est05": 12, "est2": 16}[w]
    terms = []
    for r in rs:
        terms.append((r[k], 1))
        terms.append((r[k + 1], -1))
    l, s = slog_sum(terms)
    if s == 0:
        return 0.0
    return key((l - math.log2(eff), s))


def hi_arm(rows, w):
    x, y = rate(rows, 0, w), rate(rows, 1, w)
    if x is None or y is None:
        return None
    return 1 if y > x else 0


def spearman(a, b):
    n = len(a)
    if n < 3:
        return None

    def rk(v):
        o = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2
            i = j + 1
        return r

    ra, rb = rk(a), rk(b)
    ma, mb = sum(ra) / n, sum(rb) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in ra))
    sb = math.sqrt(sum((x - mb) ** 2 for x in rb))
    if sa == 0 or sb == 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / (sa * sb)


WS = ["half", "one", "est"]
WN = {"half": "0.5^d", "one": "1", "est": "見込み"}


def analyse(rows):
    t0 = rows[0][0] - rows[0][3]
    t1 = rows[-1][0]
    segs = []
    for i in range(W):
        lo, hi = t0 + (t1 - t0) * i / W, t0 + (t1 - t0) * (i + 1) / W
        segs.append([r for r in rows if lo <= r[0] < hi or (i == W - 1 and r[0] == hi)])
    out = {}
    agree = {"est05": [0, 0], "est2": [0, 0]}
    for w in WS:
        fr, pa, pb = [], [], []
        for i in range(1, W):
            past = [r for s in segs[:i] for r in s]
            seg = segs[i]
            b = hi_arm(past, w)
            if b is None or len(seg) < 5:
                continue
            if w == "est":
                for w2 in agree:
                    b2 = hi_arm(past, w2)
                    if b2 is not None:
                        agree[w2][0] += b2 == b
                        agree[w2][1] += 1
            gap0 = seg[0][9] - seg[0][10]
            if not (gap0 > 0) or not math.isfinite(gap0):
                continue
            f = sum(1 for r in seg if int(r[1]) == b) / len(seg)
            dg = (seg[-1][10] - seg[0][10]) + (seg[0][9] - seg[-1][9])
            tk = seg[-1][0] - seg[0][0] + seg[0][3]
            integ = 0.0
            for k in range(len(seg) - 1):
                integ += max(seg[k][9] - seg[k][10], 0.0) * (seg[k + 1][0] - seg[k][0])
            ln = seg[-1][0] - seg[0][0]
            fr.append(f)
            pa.append(dg / gap0 / max(tk, 1.0))
            pb.append(1 - integ / (gap0 * ln) if ln > 0 else 0.0)
        out[w] = (spearman(fr, pa), spearman(fr, pb), len(fr))
        out[w + "_all"] = hi_arm(rows, w)
        # 全体で高い腕を選んだ割合 (区間ごとの直前までの判定で)
        al = [0, 0]
        for i in range(1, W):
            past = [r for s in segs[:i] for r in s]
            b = hi_arm(past, w)
            if b is None:
                continue
            al[0] += sum(1 for r in segs[i] if int(r[1]) == b)
            al[1] += len(segs[i])
        out[w + "_align"] = al[0] / al[1] if al[1] else None
    out["agree"] = agree
    return out


def outcome(res):
    r = res["result"]
    if r["status"] == "optimal":
        return r["time"]
    o, b = r.get("objective"), r.get("bound")
    if o is None or b is None:
        return 300 + 1.0
    return 300 + abs(o - b) / max(abs(o), abs(b), 1e-9)


res = {}
probs = []
for l in open(RES):
    r = json.loads(l)
    if r["arm"] != "r":
        continue
    res[(r["problem"], r["seed"])] = r
    if r["problem"] not in probs:
        probs.append(r["problem"])

fmt = lambda c: "-" if c is None else f"{c:+.2f}"
print("| 問題 | 種 | 回 | δ (最後) | " + " | ".join(f"{WN[w]} A / B" for w in WS) + " | 全体の高い腕 0.5^d/1/見込み | δ ×0.5・×2 の一致 |")
print("|" + "---|" * 8)
tot = {w: [0, 0, 0, 0] for w in WS}  # A 正, A 数, B 正, B 数
conc = {w: [0, 0] for w in WS}
seedvals = defaultdict(dict)
agree_tot = {"est05": [0, 0], "est2": [0, 0]}
for p in probs:
    for s in (1, 2, 3):
        rows = load(p, s)
        if len(rows) < 200:
            print(f"| {p} | {s} | {len(rows)} | (回が少ない) |" + " |" * 4)
            continue
        o = analyse(rows)
        cells = []
        for w in WS:
            a, b, n = o[w]
            cells.append(f"{fmt(a)} / {fmt(b)} ({n})")
            if a is not None:
                tot[w][0] += a > 0
                tot[w][1] += 1
            if b is not None:
                tot[w][2] += b > 0
                tot[w][3] += 1
            if (p, s) in res and o[w + "_align"] is not None:
                seedvals[(p, w)][s] = (o[w + "_align"], outcome(res[(p, s)]))
        ha = "/".join("-" if o[w + "_all"] is None else "sq"[o[w + "_all"]] for w in WS)
        ag = []
        for w2 in ("est05", "est2"):
            x, n = o["agree"][w2]
            agree_tot[w2][0] += x
            agree_tot[w2][1] += n
            ag.append("-" if n == 0 else f"{x}/{n}")
        print(f"| {p} | {s} | {len(rows)} | {rows[-1][11]:.3g} | " + " | ".join(cells) + f" | {ha} | {' · '.join(ag)} |")

for (p, w), d in seedvals.items():
    ks = sorted(d)
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            a1, o1 = d[ks[i]]
            a2, o2 = d[ks[j]]
            if a1 == a2 or o1 == o2:
                continue
            # 高い腕を多く選んだ種ほど結果がよい (小さい) ならそろう
            if (a1 - a2) * (o2 - o1) > 0:
                conc[w][0] += 1
            else:
                conc[w][1] += 1

print()
print("| 重み | A が正の (問題, 種) | B が正の (問題, 種) | 実行全体: そろう組 / 逆の組 |")
print("|---|---|---|---|")
for w in WS:
    t = tot[w]
    print(f"| {WN[w]} | {t[0]}/{t[1]} | {t[2]}/{t[3]} | {conc[w][0]} / {conc[w][1]} |")
print()
print("見込みの重みの区間ごとの高い腕が δ 1 倍と同じだった割合: " + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in agree_tot.items()))
