"""P58 で def と L0 (既定 + LINLEARN 1cdrg) を比べる (HEAD5 の依頼、2026-12-08): python analysis/linlearn_20261207/sum6.py [res6.jsonl [腕A 腕B]]
(LINPRE の粗い見は python analysis/linlearn_20261207/sum6.py analysis/linlearn_20261207/res8.jsonl A A_lp)

スレッド数ごとに次を出す。
- 解けた回の数 (optimal か infeasible で、上限以内)。片方だけ解けた回とその 2 項の p 値。
- (秒+1) の幾何平均の比 L0/def と、95% 区間。
  - 問題ごとに種の log((t_L0+1)/(t_def+1)) を平均し、問題の単位でブートストラップする (benchlib.ratio_ci)。
  - 解けない回の秒は上限とする。参考に (秒+10) の比も出す。
- 大きく負ける問題。
  - def だけが解いた回がある問題と、問題ごとの比が 1.5 倍以上の問題を挙げる。1.5 倍は報告用の目安で、ソルバーには入らない。
  - それぞれ種ごとの秒と、線形の学びの数え (足した行・使われた行・skip・線形の解析の秒) を添える。
"""

import json
import math
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import benchlib as bl  # noqa: E402

A, B = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("def", "L0")


def solved(r, tl):
    return r["result"].get("status") in ("optimal", "infeasible") and r["result"].get("time", 1e9) <= tl


def secs(r, tl):
    return r["result"]["time"] if solved(r, tl) else tl


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "res6.jsonl")
    rows = [json.loads(l) for l in open(path) if l.strip()]
    for th in sorted({r["threads"] for r in rows}, reverse=True):
        R = {}
        for r in rows:
            if r["threads"] == th:
                R[(r["prob"], r["seed"], r["arm"])] = r
        keys = sorted({(p, s) for p, s, a in R if (p, s, A) in R and (p, s, B) in R})
        probs = sorted({p for p, _ in keys})
        if not keys:
            continue
        tl = R[(keys[0][0], keys[0][1], A)].get("tl", 60)
        print(f"== {th}T ({len(probs)} 問 × 種 = {len(keys)} 回、上限 {tl} 秒) ==")
        na = sum(solved(R[(p, s, A)], tl) for p, s in keys)
        nb = sum(solved(R[(p, s, B)], tl) for p, s in keys)
        oa = sum(solved(R[(p, s, A)], tl) and not solved(R[(p, s, B)], tl) for p, s in keys)
        ob = sum(solved(R[(p, s, B)], tl) and not solved(R[(p, s, A)], tl) for p, s in keys)
        print(f"解けた回: {A} {na}  {B} {nb}  ({A} だけ {oa}、{B} だけ {ob}、2 項の p {bl.binom_two_sided(oa, oa + ob):.3f})")
        for sh in (1.0, 10.0):
            pp = {}
            for p in probs:
                ds = [math.log((secs(R[(p, s, B)], tl) + sh) / (secs(R[(p, s, A)], tl) + sh)) for q, s in keys if q == p]
                pp[p] = (sum(ds) / len(ds), len(ds))
            m, (lo, hi) = bl.ratio_ci(pp)
            ga = math.exp(sum(math.log(secs(R[(p, s, A)], tl) + sh) for p, s in keys) / len(keys)) - sh
            gb = math.exp(sum(math.log(secs(R[(p, s, B)], tl) + sh) for p, s in keys) / len(keys)) - sh
            tag = "" if sh == 1.0 else " (参考)"
            print(f"(秒+{sh:g}) の幾何平均{tag}: {A} {ga:.2f}  {B} {gb:.2f}  比 {B}/{A} {math.exp(m):.3f}  95% 区間 [{math.exp(lo):.3f}, {math.exp(hi):.3f}]")
            if sh == 1.0:
                pp1 = pp
        slow = sum(1 for p in probs if pp1[p][0] > math.log(1.05))
        fast = sum(1 for p in probs if pp1[p][0] < -math.log(1.05))
        print(f"問題ごと ((秒+1) の比で 5% 以上): {B} が速い {fast} 問、遅い {slow} 問 (2 項の p {bl.binom_two_sided(fast, fast + slow):.3f})")
        bad = [p for p in probs if pp1[p][0] >= math.log(1.5) or any(solved(R[(p, s, A)], tl) and not solved(R[(p, s, B)], tl) for q, s in keys if q == p)]
        good = [p for p in probs if pp1[p][0] <= -math.log(1.5) or any(solved(R[(p, s, B)], tl) and not solved(R[(p, s, A)], tl) for q, s in keys if q == p)]
        for title, lst in (("大きく負ける問題", bad), ("大きく勝つ問題", good)):
            print(f"{title} ({len(lst)} 問): 問題 比 | 種ごとの {A} → {B} の秒 (* は解けない) | {B} の added used skip us_lin(秒)")
            for p in sorted(lst, key=lambda p: -pp1[p][0] if title.startswith("大きく負") else pp1[p][0]):
                ss = [s for q, s in keys if q == p]
                tt = "  ".join(
                    f"{secs(R[(p, s, A)], tl):5.1f}{'' if solved(R[(p, s, A)], tl) else '*'}→{secs(R[(p, s, B)], tl):5.1f}{'' if solved(R[(p, s, B)], tl) else '*'}"
                    for s in ss
                )
                ll = defaultdict(int)
                for s in ss:
                    lb = R[(p, s, B)]["linlearn"]
                    ll["used"] += lb.get("used_rows", 0)
                    for k, v in (lb.get("s2") or {}).items():
                        ll[k] += v
                print(f"  {p:24s} {math.exp(pp1[p][0]):5.2f} | {tt} | {ll['added']:6d} {ll['used']:6d} {ll['skip']:7d} {ll['us_lin'] / 1e6:6.2f}")
        cpus = defaultdict(int)
        for r in rows:
            if r["threads"] == th:
                cpus[(r.get("cpu", "?"), r.get("commit", "?"))] += 1
        print("機械・版: " + ", ".join(f"{c} {v} 本" for c, v in cpus.items()))
        if th != min(r["threads"] for r in rows):
            print()


if __name__ == "__main__":
    main()
