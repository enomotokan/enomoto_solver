"""half・def・dbl の腕の比べの細かい集計 (候補 AD と highsmaxpar で使う): python3 arm_ana.py res_arm_s*.jsonl
問題・種ごとの秒とノード数、同じ道筋 (ノード数・下界・解が同じで両方解けた) の組を 1 とした比、def が 3 腕の中で最も遅い組の数。"""
import json, math, random, sys, collections
R = collections.defaultdict(dict); BAD = []
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); x = r["result"]; ok = x["status"] == "optimal"
        if x["status"] not in ("optimal", "time_limit"): BAD.append((r["problem"], r["seed"], r["tag"], x["status"]))
        R[r["problem"], r["seed"]][r["tag"].split("_")[-1]] = (min(x.get("time") or r["tl"], r["tl"]) if ok else r["tl"], x.get("nodes"), x.get("bound"), ok)
print("| 問題 | 種 | 秒 half / def / dbl | ノード half / def / dbl |\n|---|---|---|---|")
for k, v in sorted(R.items()):
    print(f"| {k[0]} | {k[1]} | " + " / ".join(f"{v[a][0]:.1f}" for a in ("half", "def", "dbl")) + " | " + " / ".join(str(v[a][1]) for a in ("half", "def", "dbl")) + " |")
random.seed(1)
def gm(byp, what):
    ps = list(byp); g = lambda xs: math.exp(sum(xs) / len(xs)); al = [x for p in ps for x in byp[p]]
    bs = sorted(g([x for q in random.choices(ps, k=len(ps)) for x in byp[q]]) for _ in range(2000))
    print(f"{what}: {g(al):.3f} [{bs[50]:.3f}, {bs[1949]:.3f}] ({len(ps)} 問 {len(al)} 組)")
for a, b in (("half", "def"), ("dbl", "def"), ("dbl", "half")):
    S = collections.defaultdict(list); N = collections.defaultdict(list); T = collections.defaultdict(list); same = 0
    for (p, s), v in R.items():
        x, y = v[a], v[b]; q = math.log((x[0] + 10) / (y[0] + 10)); sm = x[3] and y[3] and x[1:3] == y[1:3] and x[1] > 1  # 根で解けた組は根のカットが違いうるので入れない
        same += sm; S[p].append(0.0 if sm else q); T[p].append(q)
        if x[3] and y[3]: N[p].append(math.log(max(x[1], 1) / max(y[1], 1)))
    gm(T, f"{a}/{b} 時間"); gm(S, f"{a}/{b} 時間 (同じ道筋 {same} 組を 1)"); gm(N, f"{a}/{b} ノード (両方解けた組)")
print("\n種ごとの時間の比と、mc11・timtab1・noswot を除いた比 (HEAD5 の指定)")
EX = {"mc11", "timtab1", "noswot"}; LONG = {"gen-ip054", "assign1-5-8", "ns1116954"}  # LONG は highsmaxpar だけ
for a in ("half", "dbl"):
    for nm, cond in [(f"種 {s}", lambda p, q, s=s: q == s) for s in sorted({s for _, s in R})] + [("3 問を除く", lambda p, q: p not in EX)] + [(f"3 問を除く 種 {s}", lambda p, q, s=s: p not in EX and q == s) for s in sorted({s for _, s in R})] + ([("SWEEP-CUTS の 13 問", lambda p, q: p not in EX | LONG)] if LONG & {p for p, _ in R} else []):
        T = collections.defaultdict(list)
        for (p, s), v in R.items():
            if cond(p, s): T[p].append(math.log((v[a][0] + 10) / (v["def"][0] + 10)))
        if T: gm(T, f"{a}/def {nm}")
W = collections.Counter(max(v, key=lambda a: v[a][0]) for v in R.values() if len({v[a][1] for a in v}) == 3 and any(v[a][3] for a in v))
print("3 腕とも道筋の違う解けた組で最も遅い腕:", dict(W)); print("異常:", BAD)
