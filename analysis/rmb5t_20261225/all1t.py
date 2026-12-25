"""1T の P58 全体の比: 300 秒で回した 28 問はその比、残り 30 問 (道筋が同じ・木なし) は 1 とみなす。4T と 1T の問題ごとの比の表も出す。"""
import json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent
def load(f):
    R, o = {}, {}
    for l in open(D / f): r = json.loads(l); q = r["result"]; R[r["problem"], r["seed"], r["tag"][:3]] = (q["time"] if q["status"] in ("optimal", "infeasible") else 300, q["status"] != "time_limit")
    for (p, s, t) in R:
        if t == "def": o.setdefault(p, []).append((s, R[p, s, "def"], R[p, s, "not"]))
    return o
m = lambda v: sum(math.log((min(b[0], 300) + 10) / (min(a[0], 300) + 10)) for _, a, b in v) / len(v)
def ci(v):
    g = random.Random(1); b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(10000)); return f"{math.exp(sum(v)/len(v)):.3f} [{math.exp(b[250]):.3f}, {math.exp(b[9749]):.3f}] ({len(v)} 問)"
t1, t4 = load("res_t1_300.jsonl"), load("res_t4.jsonl")
x = {p: m(v) for p, v in t1.items()}; z = [0.0] * (58 - len(x))
print("1T の P58 全体:", ci(list(x.values()) + z), " neos5 抜き:", ci([v for p, v in x.items() if p != "neos5"] + z))
f = lambda v: "; ".join(f"s{s} {a[0]:.0f}{'' if a[1] else '*'}→{b[0]:.0f}{'' if b[1] else '*'}" for s, a, b in v)
for n, t in (("4T", t4), ("1T", t1)):
    o = sorted((m(v), p) for p, v in t.items()); print(n, "速い側:"); [print(f"  {p} {math.exp(r):.2f} ({f(t[p])})") for r, p in o[:6]]; print(n, "遅い側:"); [print(f"  {p} {math.exp(r):.2f} ({f(t[p])})") for r, p in o[::-1][:6]]; print(f"  neos5 {math.exp(m(t['neos5'])):.2f} ({f(t['neos5'])})")
