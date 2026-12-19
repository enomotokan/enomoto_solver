"""ROWSYMH 段 3 (文字 g) の比べのまとめ: python summ5.py [-v] → res5_s*.jsonl (600 秒) と res6_s*.jsonl (60 秒) の既定 (def) と g を、同じ (問題, スレッド, 種) の組で比べる (-v で 60 秒の組も 1 行ずつ)。
- 時間は解き終えない組を時間切れの秒で数え、ずらした幾何平均 (ずらし 1 秒) をとる。
- 支配のカットの数えは g の「MIP: ROWSYMH dom:」の行から (カット・カットの出たノードで分岐せずに閉じた数・分岐した数・分離の秒)。
"""
import glob
import json
import math
import re
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
DOM = re.compile(r"cuts (\d+) taus tried \d+; nodes with cuts closed without branching (\d+) branched (\d+); separation ([0-9.]+)s")


def load(pat):
    rows = {}
    for f in sorted(glob.glob(str(D / pat))):
        for l in open(f):
            r = json.loads(l)
            rows[(r["problem"], r["threads"], r["seed"], r["tag"])] = r
    return rows


def dom(r):
    for k in r.get("keep", []):
        m = DOM.search(k)
        if m:
            return int(m[1]), int(m[2]), int(m[3]), float(m[4])
    return 0, 0, 0, 0.0


def t_of(r):
    res = r["result"]
    return res["time"] if res["status"] == "optimal" else r["tl"]


def sgm(v, s=1.0):
    return math.exp(sum(math.log(x + s) for x in v) / len(v)) - s if v else float("nan")


def summarize(pat, detail):
    rows = load(pat)
    keys = sorted({k[:3] for k in rows if k[3] == "def" and k[:3] + ("g",) in rows})
    print(f"== {pat}: 組 {len(keys)}")
    for th in (1, 4):
        ks = [k for k in keys if k[1] == th]
        if not ks:
            continue
        td, tg, nd, ng = [], [], [], []
        win = lose = sd = sg = with_cuts = 0
        bad = []
        cut_tot = [0, 0, 0, 0.0]
        for k in ks:
            a, b = rows[k + ("def",)], rows[k + ("g",)]
            ra, rb = a["result"], b["result"]
            ta, tb = t_of(a), t_of(b)
            td.append(ta)
            tg.append(tb)
            sd += ra["status"] == "optimal"
            sg += rb["status"] == "optimal"
            if ra["status"] == "optimal" and rb["status"] == "optimal":
                nd.append(ra["nodes"])
                ng.append(rb["nodes"])
            if tb < ta / 1.1 and ta - tb > 1:
                win += 1
            elif tb > ta * 1.1 and tb - ta > 1:
                lose += 1
                bad.append((tb / max(ta, 1e-9), k, ta, tb))
            c = dom(b)
            with_cuts += c[0] > 0
            for i in range(4):
                cut_tot[i] += c[i]
            if detail:
                print(f"  {k[0]:24s} {th}T s{k[2]} def {ra['status'][:4]} {ta:7.1f}s {ra['nodes']:>8} | g {rb['status'][:4]} {tb:7.1f}s {rb['nodes']:>8}"
                      f" | カット {c[0]:>5} 分岐せず閉じた {c[1]:>4} 分岐 {c[2]:>4} 分離 {c[3]:.2f}s")
        node_ratio = (f"; 両方解いた {len(nd)} 組のノード比の幾何平均 "
                      f"{math.exp(sum(math.log((y + 1) / (x + 1)) for x, y in zip(nd, ng)) / len(nd)):.3f}") if nd else ""
        print(f" {th}T: 組 {len(ks)} 解き終え def {sd} g {sg}; 時間のずらした幾何平均 def {sgm(td):.2f} g {sgm(tg):.2f}"
              f" (比 {sgm(tg) / sgm(td):.3f}){node_ratio}; 1.1 倍より速い {win} 遅い {lose};"
              f" カットの出た組 {with_cuts} カット {cut_tot[0]} 分岐せず閉じた {cut_tot[1]} 分岐 {cut_tot[2]} 分離 {cut_tot[3]:.1f}s")
        for q, k, ta, tb in sorted(bad, reverse=True)[:8]:
            print(f"   遅い: {k[0]} s{k[2]} {ta:.1f} → {tb:.1f}")


if __name__ == "__main__":
    summarize("res5_s*.jsonl", True)
    summarize("res6_s*.jsonl", "-v" in sys.argv)
