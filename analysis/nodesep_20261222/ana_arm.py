#!/usr/bin/env python3
"""res_arm.jsonl と logs/arm/ のログから腕ごとの表を作る (5.11 節)。

arm.py の最初の版は SEPPROF の行を読む正規表現が誤っていた (`SEPPROF restarts N rounds M` を読めず、根の分離器の数が空)。
ここではログから読み直す。根 = 最初の SEPPROF の塊 (restarts 0)。
使い方: python3 ana_arm.py [res_arm.jsonl] > arm_table.md
"""
import gzip
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
RES = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "res_arm.jsonl"


def parse(err):
    d = {}
    m = re.findall(r"SEPPROF restarts (\d+) rounds (\d+) \(ms/round\)", err)
    cc = re.findall(r"SEPPROF restarts \d+   cands/chosen per round:(.*)", err)
    if m and cc:
        rounds = int(m[0][1])
        d["root_rounds"] = rounds
        for name, c, h in re.findall(r" (\w+) ([\d.]+)/([\d.]+) \(face", cc[0]):
            d[f"root_{name}"] = [round(float(c) * rounds), round(float(h) * rounds)]
    ib = re.findall(r"(\d+) implied bounds kept", err) or re.findall(r"(\d+) implied bounds \(", err)
    d["implied"] = int(ib[0]) if ib else None
    pre = re.findall(r"MIP: solving the root LP \(([\d.]+)s\)", err)
    d["pre_secs"] = float(pre[0]) if pre else None
    vb = re.findall(r"VB_IMPL: (\d+) variable bounds", err)
    d["vb_impl"] = int(vb[0]) if vb else None
    return d


rows = [json.loads(l) for l in open(RES)]
ARMS = ["def", "np", "npvb", "fn", "fnvb", "pi", "pivb"]
by = defaultdict(dict)
for r in rows:
    lg = D / "logs" / "arm" / f"{r['problem']}_{r['arm']}_s{r['seed']}.log.gz"
    r["diag"] = parse(gzip.open(lg, "rt", errors="replace").read()) if lg.exists() else r["diag"]
    by[r["problem"]][(r["arm"], r["seed"])] = r

print("| 問題 | 腕 | 種 | 状態 | 秒 | 節点 | 目的値 | 下界 | 根下界 | 根回数 | 含意 | VB_IMPL | 根 implbd 候補/採 | 前処理秒 |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for p, dd in by.items():
    for a in ARMS:
        for s in (1, 2, 3, 4):
            r = dd.get((a, s))
            if not r:
                continue
            x, g = r["result"], r["diag"]
            ib = g.get("root_implbd")
            print(f"| {p} | {a} | {s} | {x['status']} | {x['time']:.1f} | {x['nodes']} | {x.get('objective')} | {x.get('bound'):.6g} | "
                  f"{x.get('root_bound'):.6g} | {g.get('root_rounds')} | {g.get('implied')} | {g.get('vb_impl')} | {'%d/%d' % tuple(ib) if ib else '-'} | {g.get('pre_secs')} |")
