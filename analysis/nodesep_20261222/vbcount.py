#!/usr/bin/env python3
"""HiGHS と当方の、カットの境界の置き換えに使う可変上下界の数を問題ごとに数える (nodesep 5.8 節)。

HiGHS: 数えを足した CLI (highs_sepdbg.patch) で、経路の集約の書き出し (HIGHS_CUT_DUMP) を
  根の 2 回目の呼び出し (NODECALL=0) と、主の MIP のノードの 20 回目の呼び出し (NODECALL=20) で取り、
  その点の最良の可変上下界 (VUB/VLB) の数と、そのうち 2 非零の行にないものの数を数える。
当方: ENOMOTO_MIP_VB_IMPL=1 で 30 秒回し、`VB_IMPL: a variable bounds from b probing implications` と
  プロービングの含意の数 (ENOMOTO_MIP_DEBUG_PROBE_IMPLIED) を読む。既定では含意からの可変上下界は使わない。

  python3 vbcount.py <highs の実行ファイル> [問題 ...]  → vbcount.jsonl (追記) と表を stdout に
"""
import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parent.parent
HIGHS = Path(sys.argv[1]).resolve()
PROBS = sys.argv[2:] or ["tr12-30", "mc11", "h80x6320d", "k16x240b", "pg", "unitcal_7", "beasleyC3", "n5-3", "nexp-150-20-8-5"]
LOG = D / "logs" / "vbcount"
LOG.mkdir(parents=True, exist_ok=True)
OUT = D / "vbcount.jsonl"


def highs_dump(p, k, tl):
    f = LOG / f"{p}_h{k}.txt"
    if not f.exists():
        opt = LOG / f"{p}_h{k}.opt"
        opt.write_text(f"random_seed = 1\ntime_limit = {tl}\nthreads = 1\nmip_rel_gap = 0\n")
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", LD_LIBRARY_PATH=str(HIGHS.parent.parent / "lib"),
                   HIGHS_CUT_DUMP=str(f), HIGHS_CUT_DUMP_NODECALL=str(k))
        subprocess.run([str(HIGHS), "--options_file", str(opt), str(WT / ".miplib_cache" / f"{p}.mps")],
                       env=env, cwd=LOG, capture_output=True, timeout=tl + 300)
    if not f.exists():
        return None
    rows, vb = [], []
    for l in open(f):
        w = l.split()
        if not w:
            continue
        if w[0] == "R":
            n = int(w[4])
            rows.append(frozenset(int(w[5 + 2 * q]) for q in range(n)) if n == 2 else None)
        elif w[0] in ("VUB", "VLB"):
            vb.append((w[0], int(w[1]), int(w[2])))
    two = {r for r in rows if r is not None}
    no2 = [v for v in vb if frozenset((v[1], v[2])) not in two]
    return {"vb": len(vb), "vub": sum(v[0] == "VUB" for v in vb), "no2": len(no2), "rows": len(rows)}


def ours(p):
    f = LOG / f"{p}_ours.err"
    if not f.exists():
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_VB_IMPL="1",
                   ENOMOTO_MIP_DEBUG_PROBE_IMPLIED="1")
        r = subprocess.run([sys.executable, str(WT / "scripts" / "run_miplib_benchmark.py"), "--worker-ours",
                            str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "30", "--threads", "1"],
                           env=env, capture_output=True, text=True, timeout=600)
        f.write_text(r.stderr)
    t = f.read_text()
    m = re.findall(r"VB_IMPL: (\d+) variable bounds from (\d+) probing implications", t)
    pi = re.findall(r"(\d+) implied bounds", t)
    return {"vb_impl": int(m[0][0]) if m else None, "impl": int(m[0][1]) if m else None, "probe_implied": [int(x) for x in pi]}


rows = []
for p in PROBS:
    r = {"problem": p, "highs_root2": highs_dump(p, 0, 120), "highs_node20": highs_dump(p, 20, 300), "ours": ours(p)}
    rows.append(r)
    with open(OUT, "a") as o:
        o.write(json.dumps(r) + "\n")
    print(json.dumps(r), flush=True)

print()
print("| 問題 | HiGHS 根 2 回目: 最良の可変上下界 (2 非零の行にないもの) | HiGHS ノード 20 回目: 同じ | 当方: 含意からの可変上下界 / プロービングの含意 |")
print("|---|---|---|---|")
f = lambda h: "-" if not h else f"{h['vb']} ({h['no2']})"
for r in rows:
    o = r["ours"]
    print(f"| {r['problem']} | {f(r['highs_root2'])} | {f(r['highs_node20'])} | {o['vb_impl']} / {o['impl']} |")
