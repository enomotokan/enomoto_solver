"""harm.py の段 split・p58b・p58t4 の表 (NODE_CUT_MAXLEN だけをなくす形 ÷ 既定): python3 ana_split.py。3 問は種の引き直し、P58 は問題の引き直し。(秒+10) の比。"""
import json, math, random
from pathlib import Path
D = {(r["problem"], r["seed"], r["tag"]): r["result"] for r in map(json.loads, open(Path(__file__).with_name("res_harm.jsonl")))}
lt = lambda x: math.log(min(x["time"], 300) + 10); g = lambda v: math.exp(sum(v) / len(v)); key = lambda x: (x["status"], x["nodes"], x["objective"], x["root_bound"])
def ci(v):
    random.seed(1); b = sorted(g(random.choices(v, k=len(v))) for _ in range(4000)); return "%.3f [%.3f, %.3f]" % (g(v), b[100], b[3900])
sec = lambda x: f"{x['time']:.0f}" + ("" if x["status"] == "optimal" else "★")
for p in ("rout", "qiu", "pk1"):
    S = [s for s in range(9, 17) if (p, s, "hm_maxlen") in D and (p, s, "hm_def") in D]
    a, b = [D[(p, s, "hm_def")] for s in S], [D[(p, s, "hm_maxlen")] for s in S]; print(p, len(S), ci([lt(y) - lt(x) for x, y in zip(a, b)]), " ".join(sec(x) + "→" + sec(y) for x, y in zip(a, b)))
for s, sf in ((6, ""), (5, "_t4")):
    R = [(lt(x) - lt(D[(p, s, "hm_def" + sf)]), p, D[(p, s, "hm_def" + sf)], x) for (p, q, t), x in D.items() if q == s and t == "hm_maxlen" + sf and (p, s, "hm_def" + sf) in D]
    sm = lambda a, b: a["status"] == b["status"] == "optimal" and key(a) == key(b); o = [0 if sm(a, b) else d for d, p, a, b in R]
    print("P58", sf or "1T", "種", s, len(R), "比", ci([r[0] for r in R]), "同じは1", ci(o), "3問抜き", ci([x for x, r in zip(o, R) if r[1] not in ("mc11", "timtab1", "noswot")]), "解", sum(r[2]["status"] == "optimal" for r in R), sum(r[3]["status"] == "optimal" for r in R),
          "目的値の違い", [p for _, p, a, b in R if a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 1e-5 * max(1, abs(a["objective"]))], "同じ道筋", sum(sm(r[2], r[3]) for r in R))
    R = sorted((d, p, sec(a), sec(b)) for d, p, a, b in R if not sm(a, b)); print("  ", " ".join(f"{p} {a}→{b}" for _, p, a, b in R[:8]), "|", " ".join(f"{p} {a}→{b}" for _, p, a, b in R[-9:]))
