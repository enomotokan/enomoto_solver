"""段 5 (RCROW と LINLEARN を組む) の lcgproof 計測 res5.jsonl をまとめる

使い方: python analysis/linlearn_20261207/sum5.py
1T・4T ごとに、問題 × 腕 (A・R・L・RL) の秒・ノード数・証明の時間 (秒 − 最後に解が良くなった時刻) を種の平均で出し、
sgm10 (秒) と、勝ち負けの数 (A より 5% 以上速い・遅い)、
証明の段の LCG の数え (エンジン数・行の矛盾・行の締め・使われた行・段 5 の skip・線形の解析の時間・
RCROW の行 (LINLEARN_EXT) の足した数・矛盾・締め) を並べる。
"""

import json
import math
import os
import re
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ARMS = ["A", "R", "L", "RL"]


def proof_time(r):
    tr = r["result"].get("trace") or []
    t = r["result"]["time"]
    return t - tr[-1][0] if tr else t


def sgm(xs, s=10.0):
    return math.exp(sum(math.log(x + s) for x in xs) / len(xs)) - s


def ext_sum(r):
    """LINLEARN_EXT の行 (エンジンごと) を足し合わせる"""
    s = defaultdict(int)
    for line in r["linlearn"].get("ext") or []:
        for k, v in re.findall(r"(\w+) (\d+)", line.split(":", 1)[1]):
            s[k] += int(v)
    return s


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "res5.jsonl"))]
    for th in sorted({r["threads"] for r in rows}):
        by = defaultdict(list)
        probs = []
        for r in rows:
            if r["threads"] == th:
                by[(r["prob"], r["arm"])].append(r)
                if r["prob"] not in probs:
                    probs.append(r["prob"])
        print(f"== {th}T (種の平均。秒 / ノード / 証明の秒。* は時間切れの種があること) ==")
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
                st = "*" if any(r["result"]["status"] != "optimal" for r in rs) else ""
                tot[a] += [r["result"]["time"] for r in rs]
                line += f"{t:10.1f}{n:11.0f}{pf:8.1f}{st:1s}"
            print(line.rstrip())
        print("sgm10 (秒): " + "  ".join(f"{a} {sgm(tot[a]):.2f}" for a in ARMS) + f"  ({len(full)} 問)")
        for a in ARMS[1:]:
            win = sum(1 for x, y in zip(tot[a], tot["A"]) if x < 0.95 * y)
            lose = sum(1 for x, y in zip(tot[a], tot["A"]) if x > 1.05 * y)
            print(f"  {a:2s} 対 A (問題 × 種 {len(tot[a])} 本): 5% 以上速い {win}  遅い {lose}")
        print("証明の段の LCG (種の和): engines conflicts tightened used_rows | added skip us_lin(秒) | EXT: added conflicts tightened")
        for pr in full:
            for a in ("R", "L", "RL"):
                rs = by[(pr, a)]
                ll = defaultdict(int)
                s2 = defaultdict(int)
                ex = defaultdict(int)
                for r in rs:
                    for k in ("engines", "conflicts", "tightened", "used_rows"):
                        ll[k] += r["linlearn"].get(k, 0)
                    for k, v in (r["linlearn"].get("s2") or {}).items():
                        s2[k] += v
                    for k, v in ext_sum(r).items():
                        ex[k] += v
                if not (ll["engines"] or ex):
                    continue
                print(
                    f"  {pr:22s} {a:3s} {ll['engines']:3d} {ll['conflicts']:7d} {ll['tightened']:9d} {ll['used_rows']:6d}"
                    f" | {s2['added']:6d} {s2['skip']:7d} {s2['us_lin'] / 1e6:7.2f}"
                    f" | {ex['added']:5d} {ex['conflicts']:6d} {ex['tightened']:8d}"
                )
        cpus = defaultdict(int)
        for r in rows:
            if r["threads"] == th:
                cpus[r.get("cpu", "?")] += 1
        print("機械: " + ", ".join(f"{k} {v} 本" for k, v in cpus.items()))
        if th != max(r["threads"] for r in rows):
            print()


if __name__ == "__main__":
    main()
