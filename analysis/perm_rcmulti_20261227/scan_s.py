"""洗い出し (s_r) のログから: HEUR1T r が候補を足せる所まで届いた組、カットの途中の乱択丸めの回数・当たり・その後の新しい固定"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
reach, rr = [], []
tot = [0, 0, 0.0]
for r in map(json.loads, open(D / "res_s.jsonl")):
    L = gzip.open(D / "logs" / f"s_r_{r['problem']}_s1.log.gz", "rt").read()
    m = re.findall(r"HEUR1T r: root reduced cost: (\d+) .*?, (\d+) after", L)
    if m: reach.append((r["problem"], m))
    o = re.findall(r"OBJPROBE r: round (\d+): randomized rounding (found a solution|none) \(incumbent (\S+) -> (\S+), ([\d.]+)s", L)
    if o:
        imp = [(int(a), b0, b1) for a, f, b0, b1, _ in o if f[0] == "f"]
        tot[0] += len(o); tot[1] += len(imp); tot[2] += sum(float(x[4]) for x in o)
        nf = [int(v) for v in re.findall(r"early root reduced costs stored \((\d+)", L)]
        if imp: rr.append((r["problem"], len(o), len(imp), imp[-1][2], nf[:1], r["result"].get("objective"), r["result"].get("time")))
print("r が届いた組", len(reach), "問題", len({p.split("__")[0] for p, _ in reach}))
for x in reach: print("  ", x[0], x[1][:3])
print("乱択丸め: 回数・当たり・秒", tot, "当たった組", len(rr), "問題", len({x[0].split("__")[0] for x in rr}))
for x in rr: print("  ", *x)
json.dump([p for p, _ in reach], open(D / "reach_r.json", "w"))
