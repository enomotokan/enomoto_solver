"""候補 W (symcap.md): res_symcap.jsonl の half・dbl を def と比べる。同じ道筋 = 状態・ノード数・目的値が同じ組 (時間切れどうしはノード数が違っても、道筋が
分かれたかは分からないので、別に数える)。比は (秒 + 10) の相乗平均、時間切れは上限の秒。"""
import json, math, random, sys
from pathlib import Path
F = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "res_symcap.jsonl"
R = {(r["problem"], r["seed"], r["tag"].split("_")[1]): r for r in map(json.loads, open(F))}
def sec(r): return r["result"].get("time", r["tl"]) if r["result"].get("status") == "optimal" else r["tl"]
def path(r): x = r["result"]; return (x.get("status"), x.get("nodes"), x.get("objective"))
def ci(v):
    g = lambda w: math.exp(sum(w) / len(w)); rnd = random.Random(1); ks = sorted(v)
    b = sorted(g([sum(v[k]) / len(v[k]) for k in rnd.choices(ks, k=len(ks))]) for _ in range(2000))
    return f"{g([sum(x) / len(x) for x in v.values()]):.3f} [{b[50]:.3f}, {b[1949]:.3f}]"
print("| 問題 | 種 | half | def | dbl |\n|---|---|---|---|---|")
for p, s in sorted({k[:2] for k in R}):
    c = [R.get((p, s, a)) for a in ("half", "def", "dbl")]
    print(f"| {p} | {s} | " + " | ".join("-" if r is None else f"{r['result'].get('status')} {sec(r):.1f} 秒 {r['result'].get('nodes')} ノード" + (" (同じ道筋)" if a != "def" and c[1] and path(r) == path(c[1]) else "") for a, r in zip(("half", "def", "dbl"), c)) + " |")
for a in ("half", "dbl"):
    raw, one, same, n = {}, {}, 0, 0
    for (p, s, t), r in R.items():
        d = R.get((p, s, "def"))
        if t != a or d is None: continue
        n += 1; q = path(r) == path(d); same += q; l = math.log((sec(r) + 10) / (sec(d) + 10))
        raw.setdefault(p, []).append(l); one.setdefault(p, []).append(0.0 if q else l)
    if n: print(f"{a}/def: {n} 組、同じ道筋 {same} 組、時間の比 {ci(raw)}、同じ道筋を 1 とみた比 {ci(one)}")
