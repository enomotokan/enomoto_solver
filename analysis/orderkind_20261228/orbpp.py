"""ORBPP_REPROBE の秒と固定の数を、この調べのログ (kc_*・kx_*) から数える。python3 orbpp.py > orbpp.txt"""
import glob, gzip, json, re
T = {}
for f in ("res_conf_t1.jsonl", "res_x1_t1.jsonl", "res_x2_t1.jsonl"):
    for r in map(json.loads, open(f)): T[r["tag"], r["problem"], r["seed"]] = r["result"].get("time")
n = 0
for (t, p, s), sec in sorted(T.items(), key=lambda x: (x[0][1], x[0][2], x[0][0])):
    L = gzip.open(f"../removeC_20261224/logs/{t}_{p}_s{s}.log.gz", "rt", errors="replace").read(); n += 1
    for m in re.finditer(r"ORBPP_REPROBE: (\d+) rounds, fixed by propagation (\d+), by the orbitopes (\d+), by probing (\d+), free binaries (\d+) -> (\d+), redundant rows dropped (\d+) \(([\d.]+)s\)", L):
        if float(m[8]) >= 0.05: print(p, t, f"s{s}", f"全体 {sec:.1f} 秒", f"この段 {m[8]} 秒", "固定", f"{m[2]}+{m[3]}+{m[4]}", "消した行", m[7])
print("ログ", n)
