"""木が主因の問題で、木の下界の伸びの差を「木の秒 × ノード/秒 × ノードあたりの伸び」に割る (HEAD5 の依頼 12-24、既存のログ)。
python3 treesplit.py <ログの場所> <札の頭>
伸びは g の減り (木の始まりの下界から終わりまで。再スタートの後の根での伸びも含む = decomp の rst + tree)。
割り方は log の比 (H ÷ 当): 秒・ノード毎秒・ノードあたりの伸び。どちらかの伸びが 0 なら割れない。
反復/ノード: 当方は node_iters ÷ ノード (強分枝を除く) と sb_iters ÷ ノード、HiGHS は LpIters (強分枝を含む全部) の木の間の増え ÷ ノード。"""
import json, math, re, sys
from pathlib import Path
import logparse as L
import decomp as D
P = "glass4 neos-4954672-berkel map10 traininstance2 csched008 reblock115 sct2 radiationm18-12-05".split()


def main(dn, tag):
    print("| 問題 | 木の伸び 当/H | 木の秒 当/H | ノード/秒 当/H | 伸び/ノード 当/H | 割合 (秒・速さ・伸び、H÷当 の倍) | 反復/ノード 当 (ノード+強分枝)/H | 木の行・カット 当 | 再スタート 当/H | 終わりの暫定解の g 当/H |\n|---|---|---|---|---|---|---|---|---|---|")
    for p in P:
        lo, lh = Path(dn) / f"{tag}{p}_ours.log.gz", Path(dn) / f"{tag}{p}_highs.log.gz"
        r = D.one(p, lo, lh, 300); o, h = r["o"], r["h"]; opt = D.solu[p]["value"]
        txt = L._open(lo).read(); res = [json.loads(l) for l in txt.splitlines() if l.startswith('{"status')][-1]
        resh = [json.loads(l) for l in L._open(lh).read().splitlines() if l.startswith('{"status')][-1]
        g = lambda x: abs(x - opt) / max(1, abs(opt)) if x is not None and math.isfinite(float(x)) else math.nan
        q = {}
        for k, x, e in (("o", o, res["time"]), ("h", h, resh["time"])):
            G = x["tree"] + x["rst"]; s = max(e - x["troot"], 1e-3); q[k] = (G, s, x["nodes"] / s, G / max(x["nodes"], 1))
        a, b = q["o"], q["h"]; f = lambda i: b[i] / a[i] if a[i] > 0 else math.inf
        nl = re.findall(r"MIP:\s+\d+\.\d+s nodes\s+(\d+) open.*?lp_iters (\d+) sb_iters (\d+).*?node_iters (\d+)", txt); tot = [0, 0, 0]; prev = None
        for x in nl + [None]:  # 再スタートで 0 に戻る数を足し合わせる
            y = tuple(map(int, x)) if x else None
            if prev and (y is None or y[0] < prev[0]): tot = [tot[0] + prev[0], tot[1] + prev[2], tot[2] + prev[3]]
            prev = y
        n = max(tot[0], 1); hh = L.highs(lh); it = [(t, i) for (t, *_), i in zip(hh["pts"], hh["lpit"])]
        i0 = next((i for (t, i) in it if t >= h["troot"]), math.nan); hi = (it[-1][1] - i0) / max(h["nodes"], 1)
        nd = re.findall(r"node diag: nodes \d+ node LPs \d+ mean rows (\S+) .*?sep rounds (\d+) added (\d+)", txt)
        F = lambda x: f"{x:.3g}"
        print(f"| {p} | {F(a[0])}/{F(b[0])} | {a[1]:.0f}/{b[1]:.0f} | {F(a[2])}/{F(b[2])} | {F(a[3])}/{F(b[3])} | {F(f(1))}・{F(f(2))}・{F(f(3))} | {tot[2] / n:.1f}+{tot[1] / n:.1f}/{hi:.1f} | 平均の行 {'・'.join(x[0] for x in nd)}、分離 {'・'.join(x[1] for x in nd)} 回 {'・'.join(x[2] for x in nd)} 本 | {r['ro']}/{r['rh']} | {F(g(res['objective']))}/{F(g(resh['objective']))} |")


if __name__ == "__main__": main(*sys.argv[1:3])
