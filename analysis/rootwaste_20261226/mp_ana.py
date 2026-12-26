"""ENOMOTO_MIP_MPSEP_LOG の印 (MPSEP_ROUND) から、mpsep を回したラウンドで目的値が上がったかと、上がらなかったラウンドの mpsep の秒を数える。
python3 mp_ana.py 札 → 問題ごとに: 回したラウンド、上がったラウンド、mpsep の秒 (全部・上がらなかった分)、全体の秒に対する割合 (節約の上の幅)"""
import gzip, json, re, sys
from pathlib import Path
tag = sys.argv[1]; R = {}
for l in open("res_mp.jsonl"):
    r = json.loads(l)
    if r["tag"] == tag: R[r["problem"]] = r
tot_sv = tot_t = 0.0
for p, r in R.items():
    t = gzip.open(Path("logs") / f"{tag}_{p}_s1_ours.log.gz", "rt").read().splitlines()
    n = up = 0; s_all = s_no = 0.0
    for i, l in enumerate(t):
        m = re.match(r"MIP: cut round (\d+): MPSEP_ROUND obj before (\S+), points \d+, extra candidates \d+, secs ([0-9.]+)", l)
        if not m: continue
        rd, o0, sec = m[1], float(m[2]), float(m[3])
        after = next((float(mm[1]) for l2 in t[i + 1:i + 400] if (mm := re.match(rf"MIP: cut round {rd}: \d+ cuts .*? obj (\S+) \(", l2))), None)
        n += 1; s_all += sec
        if after is not None and after - o0 > 1e-4 * max(abs(after), 1.0): up += 1
        else: s_no += sec
    T = r["result"]["time"]; tot_sv += s_no; tot_t += T
    print(f"{p:22} 回した {n:3d} 上がった {up:3d}  mpsep {s_all:7.3f} 秒 (上がらなかった分 {s_no:7.3f})  全体 {T:6.1f} 秒  上の幅 {100*s_no/max(T,1e-9):5.2f}%")
print(f"合計: 上がらなかったラウンドの mpsep {tot_sv:.2f} 秒 / 全体 {tot_t:.1f} 秒 = {100*tot_sv/max(tot_t,1e-9):.2f}%")
