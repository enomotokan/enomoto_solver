"""得の確かめの 15 問を選ぶ (測る前に 1 回だけ回し、結果を見て入れ替えない): python3 pick15.py -> pick15.json
母集団: rel240g の 4T・元の並び・1e-4 で、HiGHS の終わりの解が相対 1e-4 より良い (当方に解がないものを含む) か、
HiGHS が 1e-4 まで解けて、当方は解けないか 2 倍以上の秒がかかった問題。前に測った 12 問と P58 は除く。乱数の種 20261229。"""
import glob, json, random
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; G = R / "analysis/rel240g_20261228"; Q = {}
for f in sorted(glob.glob(str(G / "res_fix_s*.jsonl"))) + sorted(glob.glob(str(G / "res_s*.jsonl"))):
    for r in map(json.loads, open(f)):
        if r["th"] == 4 and r["gap"] == 1e-4 and r["perm"] == 0: Q.setdefault((r["problem"], r["solver"]), r)
seen = {"neos-2746589-doon", "cmflsp50-24-8-8", "neos-4413714-turia", "nexp-150-20-8-5", "irish-electricity", "snp-02-004-104", "csched007", "dws008-01",
        "neos-933966", "neos-3216931-puriri", "neos-848589", "neos-1122047", "csched008", "ns1116954"}
p58 = set(json.load(open(R / "analysis/lcggain_20261208/p58.json")))
A, B = [], []
for p in sorted({k[0] for k in Q}):
    o, h = Q[p, "ours"], Q[p, "highs"]; zo, zh = o.get("objective"), h.get("objective")
    if zh is None: continue
    if zo is None or (o.get("sense", "min") == "min" and abs(zo - zh) > 1e-4 * max(1, abs(zo), abs(zh)) and abs(zh - h["bound"]) < abs(zo - h["bound"])): A.append(p)
    elif h["status"] == "optimal" and (o["status"] != "optimal" or o["time"] >= 2 * h["time"]): B.append(p)
pop = [p for p in sorted(A + B) if p not in seen and p not in p58]
pick = random.Random(20261229).sample(pop, min(15, len(pop)))
json.dump(dict(better=A, faster=B, population=pop, pick=pick), open(D / "pick15.json", "w"), indent=1)
print(len(A), len(B), len(pop), pick)
