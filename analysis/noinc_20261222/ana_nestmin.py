#!/usr/bin/env python3
"""nestmin (HEAD5 の依頼、2026-12-22): res_gkoa_min.jsonl とログから、腕ごと・問題ごとに解の有無・最初の解の時刻と値・最後の値・
サブ MIP の手間の割合を出す。手間の割合 = 外側の求解が呼んだサブ MIP (深さ 1) の秒の合計 / 求解の秒。
VERBOSE のある腕 (nestwide) は "SMT begin id=… parent=M" の id の "SMT end … secs=" を足す (入れ子の中のサブ MIP は親の秒に含まれるので数えない)。
VERBOSE のない腕は入れ子の行が出ないので、"MIP:   sub-MIP: …, X.XXs," の行を全部足す。"""
import gzip, json, re, pathlib
D = pathlib.Path(__file__).resolve().parent
def submip_secs(p):
    top, tot_v, tot_l, verbose = set(), 0.0, 0.0, False
    for s in gzip.open(p, "rt", errors="replace"):
        m = re.search(r"SMT begin id=(\d+) parent=(\S+)", s)
        if m:
            verbose = True
            if m.group(2) == "M": top.add(m.group(1))
            continue
        m = re.search(r"SMT end id=(\d+) .*secs=([\d.]+)", s)
        if m and m.group(1) in top: tot_v += float(m.group(2)); continue
        m = re.match(r"MIP:   sub-MIP: \d+ free columns.*?, ([\d.]+)s,", s)
        if m: tot_l += float(m.group(1))
    return tot_v if verbose else tot_l
import os
RES = os.environ.get("RES", "res_gkoa_min.jsonl"); LOGS = os.environ.get("LOGS", "logs_gkoa_min")
rows = [json.loads(l) for l in open(D / RES)]
print("問題 腕 種 | 最初の解の秒 最初の値 | 最後の値 | 限界値 | ノード | サブMIP秒 割合")
agg = {}
for r in rows:
    x = r["result"]; p, a, s = r["problem"], r["solver"], r["seed"]
    sec = submip_secs(D / LOGS / f"{p}_{a}_t1_s{s}.log.gz"); t = x["time"]
    ft = x["first_solution_time"]; fo = x["first_solution_objective"]; ob = x["objective"]
    print(f"{p} {a} {s} | {ft and round(ft,1)} {fo and round(fo,1)} | {ob and round(ob,1)} | {round(x['bound'],1)} | {x['nodes']} | {sec:.1f} {sec/t:.3f}")
    g = agg.setdefault((p, a), [0, 0, []]); g[0] += 1; g[1] += ob is not None; g[2].append(sec / t)
print("\n問題 腕: 解あり/本数、サブ MIP の手間の割合の平均")
for (p, a), (n, k, fr) in agg.items(): print(f"{p} {a}: {k}/{n}  {sum(fr)/len(fr):.3f}")
