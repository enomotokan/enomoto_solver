"""harm.py の表: python3 ana_harm.py [腕=hm_b2d]。害の問題は種ごとの対の bootstrap (種を引き直す)、P58 は問題ごと。(秒+10) の比、時間切れは 300 秒。"""
import json, math, random, sys
from pathlib import Path
D = {(r["problem"], r["seed"], r["tag"]): r["result"] for r in map(json.loads, open(Path(__file__).with_name("res_harm.jsonl")))}
A = sys.argv[1] if len(sys.argv) > 1 else "hm_b2d"; lt = lambda x: math.log(min(x["time"], 300) + 10); g = lambda v: math.exp(sum(v) / len(v))
key = lambda x: (x["status"], x["nodes"], x["objective"], x["root_bound"])
def ci(v):
    random.seed(1); b = sorted(g(random.choices(v, k=len(v))) for _ in range(4000)); return "%.3f [%.3f, %.3f]" % (g(v), b[100], b[3900])
sec = lambda x: f"{x['time']:.0f}" + ("" if x["status"] == "optimal" else "★")
for p, sf in (("timtab1", ""), ("eil33-2", ""), ("neos5", "_t4")):
    S = [s for s in range(5, 13) if (p, s, A + sf) in D and (p, s, "hm_def" + sf) in D]
    if not S: continue
    a, b = [D[(p, s, "hm_def" + sf)] for s in S], [D[(p, s, A + sf)] for s in S]
    print(p, sf or "1T", len(S), "比", ci([lt(y) - lt(x) for x, y in zip(a, b)]), " ".join(sec(x) + "→" + sec(y) for x, y in zip(a, b)))
R = [(lt(x) - lt(D[(p, s, "hm_def")]), p, D[(p, s, "hm_def")], x) for (p, s, t), x in D.items() if t == A and s == 5 and (p, s, "hm_def") in D]
sm = lambda a, b: a["status"] == b["status"] == "optimal" and key(a) == key(b)
v = [d for d, *_ in R]; o = [0 if sm(a, b) else d for d, p, a, b in R]
print("P58 種 5", len(R), "比", ci(v), "同じは1", ci(o), "3問抜き", ci([x for x, r in zip(o, R) if r[1] not in ("mc11", "timtab1", "noswot")]), "解", sum(a["status"] == "optimal" for _, _, a, _ in R), sum(b["status"] == "optimal" for *_, b in R),
      "目的値の違い", [p for _, p, a, b in R if a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 1e-5 * max(1, abs(a["objective"]))])
R = sorted((d, p, sec(a), sec(b)) for d, p, a, b in R if not sm(a, b)); print(" ".join(f"{p} {a}→{b}" for _, p, a, b in R[:8]), "|", " ".join(f"{p} {a}→{b}" for _, p, a, b in R[-10:]))
