"""段 4 (個数の形を節の代わりに) の計測 res4.jsonl をまとめる

使い方: python analysis/linlearn_20261207/sum4.py
1T・4T ごとに、問題 × 腕 (A・A_d・A_dr) の秒・ノード数・証明の時間 (秒 − 最後に解が良くなった時刻) を種の平均で出し、
sgm10 (秒) と、段 4 の数え (replaced・card_decl・個数の形の行の調べ・何かした・成果)、使われた行、線形の解析の時間を並べる。
"""

import json
import math
import os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ARMS = ["A", "A_d", "A_dr"]


def proof_time(r):
    tr = r["result"].get("trace") or []
    t = r["result"]["time"]
    return t - tr[-1][0] if tr else t


def sgm(xs, s=10.0):
    return math.exp(sum(math.log(x + s) for x in xs) / len(xs)) - s


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "res4.jsonl"))]
    for th in sorted({r["threads"] for r in rows}):
        by = defaultdict(list)
        for r in rows:
            if r["threads"] == th:
                by[(r["prob"], r["arm"])].append(r)
        probs = []
        for r in rows:
            if r["threads"] == th and r["prob"] not in probs:
                probs.append(r["prob"])
        print(f"== {th}T (種の平均。秒 / ノード / 証明の秒) ==")
        print(f"{'問題':24s}" + "".join(f"{a:>30s}" for a in ARMS))
        tot = {a: [] for a in ARMS}
        full = []
        for pr in probs:
            if not all(by[(pr, a)] for a in ARMS) or len({len(by[(pr, a)]) for a in ARMS}) != 1:
                continue
            full.append(pr)
            line = f"{pr:24s}"
            for a in ARMS:
                rs = by[(pr, a)]
                t = sum(r["result"]["time"] for r in rs) / len(rs)
                n = sum(r["result"]["nodes"] for r in rs) / len(rs)
                pf = sum(proof_time(r) for r in rs) / len(rs)
                st = "".join("" if r["result"]["status"] == "optimal" else "*" for r in rs)
                tot[a] += [r["result"]["time"] for r in rs]
                line += f"{t:10.1f}{n:11.0f}{pf:8.1f}{st:1s}"
            print(line.rstrip())
        print("sgm10 (秒): " + "  ".join(f"{a} {sgm(tot[a]):.2f}" for a in ARMS) + f"  ({len(full)} 問)")
        print("段 4 の数え (種の和): replaced card_decl card_chk card_did card_prod | added used_rows conflicts tightened | us_lin (秒)")
        for pr in full:
            for a in ("A_d", "A_dr"):
                rs = by[(pr, a)]
                s2 = defaultdict(int)
                ll = defaultdict(int)
                for r in rs:
                    for k, v in (r["linlearn"].get("s2") or {}).items():
                        s2[k] += v
                    for k in ("used_rows", "conflicts", "tightened"):
                        ll[k] += r["linlearn"].get(k, 0)
                print(
                    f"  {pr:22s} {a:5s} {s2['replaced']:7d} {s2['card_decl']:5d} {s2['card_chk']:9d} {s2['card_did']:7d} {s2['card_prod']:7d}"
                    f" | {s2['added']:6d} {ll['used_rows']:6d} {ll['conflicts']:6d} {ll['tightened']:7d} | {s2['us_lin'] / 1e6:7.2f}"
                )
        cpus = defaultdict(int)
        for r in rows:
            if r["threads"] == th:
                cpus[r.get("cpu", "(記録なし: 再起動の前の機械)")] += 1
        print("機械: " + ", ".join(f"{k} {v} 本" for k, v in cpus.items()))
        if th != max(r["threads"] for r in rows):
            print()


if __name__ == "__main__":
    main()
