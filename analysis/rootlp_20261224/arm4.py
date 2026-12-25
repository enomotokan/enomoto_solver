"""4T の 4 腕 (既定・p・g・組、種 4〜8、res_grp4arm.jsonl) の比べ。比は (腕 + 1 秒)/(既定 + 1 秒) の幾何平均、区間は (問題, 種) の対を問題の中で取り直した 95%。
働いた回で選ばず、回した組を全部数える (働いた回だけを選ぶと長く走った回に偏る)。"""
import json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}
for l in open(D / "res_grp4arm.jsonl"):
    r = json.loads(l); R[r["problem"], r["seed"], r["tag"].split("_")[0]] = r["result"]
P = sorted({k[0] for k in R}); SD = sorted({k[1] for k in R}); random.seed(1)
CTL = {"pk1", "physiciansched6-2"}
q = lambda p, s, a: math.log((R[p, s, a]["time"] + 1) / (R[p, s, "def"]["time"] + 1))
def ci(ps, a):
    d = {p: [q(p, s, a) for s in SD if (p, s, a) in R and (p, s, "def") in R] for p in ps}; n = sum(map(len, d.values()))
    b = sorted(sum(sum(random.choices(v, k=len(v))) for v in d.values()) / n for _ in range(20000))
    return "%.3f [%.3f, %.3f]" % tuple(math.exp(x) for x in (sum(map(sum, d.values())) / n, b[500], b[-501]))
print("問題 | p | g | 組")
for p in P: print(p, "|", " | ".join(ci([p], a) for a in ("p", "g", "tpg")), "| 遅い側", [sum(q(p, s, a) > 0 for s in SD if (p, s, a) in R) for a in ("p", "g", "tpg")])
for n, ps in (("遅れの疑いの 6 問", [p for p in P if p not in CTL]), ("対照 2 問", sorted(CTL)), ("8 問", P)): print(n, "|", " | ".join(ci(ps, a) for a in ("p", "g", "tpg")))
for a in ("def", "p", "g", "tpg"): print(a, "解けた", sum(v["status"] == "optimal" for k, v in R.items() if k[2] == a), "/", sum(k[2] == a for k in R))
