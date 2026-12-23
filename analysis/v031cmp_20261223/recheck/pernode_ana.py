#!/usr/bin/env python3
"""pernode.sh のログから段ごとの秒と 1 ノードあたりの手間を並べる。
- 手間の時計 (MIP: TICKS の部分ごとの生の数 × 重み、src/ticks.rs の既定の重み、1 手間 ≒ 1 ns) を秒にしたもの。
- 木の始まり (TRSTAT: tree start の outer 秒) と終わりの秒、再スタートの回数、ノード数、ノードの LP の反復 (node diag)。
使い方: python3 pernode_ana.py ログ...  (引数なしなら pernode_logs/*.log)"""
import json, re, sys, glob, os
W = {"lp": 3.48, "prop": 5.55, "sep": 31.7, "pre": 84.0, "heur": 16.6, "node": 235.0, "lpit": 9063.0, "lu": 2.11, "lum": 2.11}
files = sys.argv[1:] or sorted(glob.glob(os.path.join(os.path.dirname(__file__) or ".", "pernode_logs", "*.log")))
print("ログ | 秒 | ノード | 根の下界 | 再スタート | 最後の木の始め (秒) | 木の秒 | 手間の秒: lp+lpit+lu+lum / prop / sep / pre / heur / node | ノード LP / 反復 / 反復/LP / LP 秒 | 1 ノードの手間 (ms)")
for f in files:
    s = open(f, errors="replace").read()
    js = [l for l in s.splitlines() if l.startswith("{")]
    d = json.loads(js[-1]) if js else {}
    tk = re.findall(r"^MIP: TICKS cpu ([\d.]+) total (\d+) (.*)$", s, re.M)
    parts = {}
    if tk:
        kv = tk[-1][2].split()
        parts = {kv[i]: int(kv[i + 1]) for i in range(0, len(kv) - 1, 2)}
    sec = {k: parts.get(k, 0) * W[k] * 1e-9 for k in W}
    lpsec = sec["lp"] + sec["lpit"] + sec["lu"] + sec["lum"]
    tree = re.findall(r"TRSTAT: tree start outer ([\d.]+)", s)
    rst = len(re.findall(r"^MIP: restart \d+ \(", s, re.M))
    nd = re.findall(r"^MIP: node diag: nodes (\d+) node LPs (\d+) mean rows ([\d.]+) iters (\d+) \(([\d.]+)/LP\) LP secs ([\d.]+)", s, re.M)
    t = d.get("time", float("nan")); n = d.get("nodes", 0)
    t0 = float(tree[-1]) if tree else float("nan")
    tot = sum(sec.values())
    ndl = nd[-1] if nd else ("-",) * 6
    print(f"{os.path.basename(f)} | {t:.1f} | {n} | {d.get('root_bound') or float('nan'):.4f} | {rst} | {t0:.2f} | {t - t0:.1f} | "
          f"{lpsec:.2f} / {sec['prop']:.2f} / {sec['sep']:.2f} / {sec['pre']:.2f} / {sec['heur']:.2f} / {sec['node']:.2f} | "
          f"{ndl[1]} / {ndl[3]} / {ndl[4]} / {ndl[5]} | {1e3 * tot / max(n, 1):.3f}")
