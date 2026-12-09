"""LINPRE と係数の締め (PROBE_STRENGTHEN・IMPLAGG) の比べ res7b.jsonl をまとめる: python analysis/linlearn_20261207/sum7.py

lcgproof の 19 問、1T、種 1、60 秒、ENOMOTO_MIP_LOG=1 (数えを取るため。秒の比べには使わない)。問題ごとに、腕ごとの秒 (* は時間切れ)・根の下界と、
LINPRE の数え (置き換え・預け・候補・選ばれ・解を切った行)、PROBE_STRENGTHEN が置き換えた行、IMPLAGG が締めた係数、組にしたときの各数えを並べる。
"""

import json
import os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ARMS = ["A", "A_lp", "A_ps", "A_ia", "A_lpps", "A_lpia"]


def main():
    by = defaultdict(dict)
    for l in open(os.path.join(HERE, "res7b.jsonl")):
        r = json.loads(l)
        by[r["prob"]][r["arm"]] = r
    print(f"{'問題':22s}" + "".join(f"{a:>18s}" for a in ARMS))
    bad = []
    for p, d in by.items():
        if not all(a in d for a in ARMS):
            continue
        line = f"{p:22s}"
        for a in ARMS:
            x = d[a]["result"]
            rb = x.get("root_bound")
            st = "" if x["status"] == "optimal" else ("!" if x["status"] == "infeasible" else "*")
            line += f"{x['time']:6.1f}{st:1s}/{(rb if rb is not None else float('nan')):10.4g}"
            if x["status"] == "infeasible":
                bad.append((p, a))
        print(line.rstrip())
    print()
    print("数え: LINPRE (置き換え 預け 候補 選ばれ 解を切った行) | PS の行 | IA の係数 | LINPRE+PS: LINPRE の置き換え・PS の行 | LINPRE+IA: LINPRE の置き換え・IA の係数")
    for p, d in by.items():
        if not all(a in d for a in ARMS):
            continue
        lp = d["A_lp"]["linlearn"].get("linpre", {})
        lps, lpi = d["A_lpps"]["linlearn"], d["A_lpia"]["linlearn"]
        print(
            f"  {p:22s} {lp.get('replaced', 0):4d} {lp.get('stashed', 0):5d} {lp.get('offered', 0):4d} {lp.get('chosen', 0):4d} {lp.get('sol_bad', 0):3d}"
            f" | {d['A_ps']['linlearn']['ps_rows']:6d} | {d['A_ia']['linlearn']['ia_coefs']:6d}"
            f" | {lps.get('linpre', {}).get('replaced', 0):4d} {lps['ps_rows']:6d} | {lpi.get('linpre', {}).get('replaced', 0):4d} {lpi['ia_coefs']:6d}"
        )
    # 目的値の食い違い (最適と返した腕の値が、ほかの腕の暫定解より悪い・実行不能と返した)
    print()
    for p, d in by.items():
        objs = {a: d[a]["result"].get("objective") for a in d}
        opt = {a: o for a, o in objs.items() if d[a]["result"]["status"] == "optimal" and o is not None}
        best = min((o for o in objs.values() if o is not None), default=None)
        for a, o in opt.items():
            if best is not None and o > best + 1e-6 * (1 + abs(best)):
                print(f"食い違い: {p} {a} は {o} を最適と返したが、ほかの腕の解 {best} の方が良い")
    for p, a in bad:
        print(f"実行不能と返した: {p} {a}")


if __name__ == "__main__":
    main()
