#!/usr/bin/env python3
"""解探しの組 (primalset) の物差し: 最初の解の時刻・primal integral・最終の主ギャップを、腕ごとに並べる。

使い方: python analysis/primalset_20261211/summ.py 結果.jsonl [結果2.jsonl ...] [--tl 秒] [--base 腕]
  - 結果の行は rel240c などと同じ形 ({"problem", "cfg", "seed", "tl", "result": {"objective", "first_solution_time", "trace": [[秒, 値], ...]}})。
  - 既知の値は analysis/rel240c_20261204/solu.json (opt・best)。既知の値がない問題は主ギャップ・PI を出さず、最初の解の時刻だけ数える。
  - 主ギャップ: |z − z*| / max(|z|, |z*|)。解なし・符号が逆なら 1 (cpsat_20261202 と同じ定義)。
  - primal integral (PI): 主ギャップを 0〜tl 秒で積分して tl で割る (0〜1、小さいほど良い。解が出るまでは 1)。
  - 最初の解の時刻: ずらし 1 秒の幾何平均 (解なしは tl)。
  - 腕どうしの比は、同じ (問題, 種) の組だけで取る。比 = 腕 / 基準の腕 (小さいほど良い)。
閾値は置かない。集計の分け方は問題の組だけ。
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOLU = json.load(open(HERE.parent / "rel240c_20261204" / "solu.json"))
PROBS = set(json.load(open(HERE / "problems.json")))


def gap(z, p):
    s = SOLU.get(p)
    if z is None:
        return 1.0
    if not s or s.get("kind") not in ("opt", "best"):
        return None
    v = s["value"]
    if abs(z - v) <= 1e-9 * max(1.0, abs(v)):
        return 0.0
    if z * v < 0:
        return 1.0
    return min(1.0, abs(z - v) / max(abs(z), abs(v), 1e-12))


def pi(trace, p, tl):
    if not SOLU.get(p) or SOLU[p].get("kind") not in ("opt", "best"):
        return None
    pts = sorted((t, z) for t, z in (trace or []) if t <= tl)
    acc, last_t, last_g = 0.0, 0.0, 1.0
    for t, z in pts:
        acc += last_g * (t - last_t)
        last_t, last_g = t, gap(z, p)
    acc += last_g * (tl - last_t)
    return acc / tl


def main():
    args = sys.argv[1:]
    tl_over, base = None, None
    if "--tl" in args:
        i = args.index("--tl"); tl_over = float(args[i + 1]); del args[i:i + 2]
    if "--base" in args:
        i = args.index("--base"); base = args[i + 1]; del args[i:i + 2]
    R = defaultdict(dict)
    for f in args:
        for line in open(f):
            d = json.loads(line)
            if d["problem"] not in PROBS:
                continue
            r = d["result"]
            tl = tl_over or d.get("tl", 600)
            fst = r.get("first_solution_time")
            R[(d["problem"], d.get("seed", 1))][d["cfg"]] = {
                "first": min(fst, tl) if fst is not None else tl,
                "gap": gap(r.get("objective"), d["problem"]),
                # 履歴が無いのに解がある回 (PyPI 0.2.1 など MIP-INC を出さない版) は PI を出さない (1 と数えると誤る)
                "pi": None if (not r.get("trace") and r.get("objective") is not None) else pi(r.get("trace"), d["problem"], tl),
                "solved": r.get("objective") is not None,
            }
    arms = sorted({a for v in R.values() for a in v})
    base = base or arms[0]
    print(f"組 {len(R)} (問題, 種)、腕 {arms}、基準 {base}")
    for a in arms:
        ks = [k for k, v in R.items() if a in v and base in v]
        if not ks:
            continue
        sg = lambda xs: math.exp(sum(math.log(x + 1.0) for x in xs) / len(xs)) - 1.0
        f_a = sg([R[k][a]["first"] for k in ks]); f_b = sg([R[k][base]["first"] for k in ks])
        pis = [(R[k][a]["pi"], R[k][base]["pi"]) for k in ks if R[k][a]["pi"] is not None and R[k][base]["pi"] is not None]
        gps = [(R[k][a]["gap"], R[k][base]["gap"]) for k in ks if R[k][a]["gap"] is not None and R[k][base]["gap"] is not None]
        nsol = sum(R[k][a]["solved"] for k in ks)
        mpi = sum(x for x, _ in pis) / len(pis) if pis else float("nan")
        mpi_b = sum(y for _, y in pis) / len(pis) if pis else float("nan")
        mg = sum(x for x, _ in gps) / len(gps) if gps else float("nan")
        mg_b = sum(y for _, y in gps) / len(gps) if gps else float("nan")
        win = sum(1 for x, y in pis if x < y - 1e-9); lose = sum(1 for x, y in pis if x > y + 1e-9)
        print(f"{a:>16}: 組 {len(ks)} 解あり {nsol} | 最初の解 SGM {f_a:.1f}s (基準 {f_b:.1f}s) | "
              f"PI 平均 {mpi:.4f} (基準 {mpi_b:.4f}) 勝ち/負け {win}/{lose} | 最終の主ギャップ平均 {mg:.4f} (基準 {mg_b:.4f})")


if __name__ == "__main__":
    main()
