"""rebasis の表: python3 table.py [腕,腕=off,r,rs]。秒は起動からの差。「1 回目の終わり」= round 2 done (解き直しの始まり)、根の LP まで・木の始まりまでは解き直しの始まりから。揺れの小さい順に並べた 2 つと全体の秒。"""
import collections, gzip, json, math, re, sys
R = [json.loads(l) for l in open("res.jsonl")]; T = collections.defaultdict(dict)
def times(r):
    L = [(float(m[1]), m[2]) for l in gzip.open(f"logs/{r['p']}__q{r['q']}_s{r['s']}_{r['arm']}.log.gz", "rt", errors="replace") if (m := re.match(r"\[ *([\d.]+)\] (.*)", l))]
    a = next((t for t, l in L if "COMPSPLIT: round 2 done" in l), None)
    if a is None: return None, None, None
    f = lambda k: next((t - a for t, l in L if t > a and k in l), None)
    return a, f("MIP: root LP 5."), f("TRSTAT: tree start")
for r in R: T[r["p"], r["q"], r["s"]][r["arm"]] = (r, *times(r))
A = (sys.argv[1] if len(sys.argv) > 1 else "off,r,rs").split(","); F = lambda x: "—" if x is None else f"{x:.1f}"
print("| 並び | 種 | " + " | ".join(f"{h} {a}" for h in ("根の LP まで", "木の始まりまで", "全体", "ノード") for a in A) + " |\n|" + "---|" * (2 + 4 * len(A)))
S = collections.defaultdict(list)
for k in sorted(T):
    d = T[k]
    if not all(a in d for a in A): continue
    print(f"| q{k[1]} | {k[2]} | " + " | ".join([F(d[a][i]) for i in (2, 3) for a in A] + [("" if d[a][0]["status"] == "optimal" else ">") + F(d[a][0]["time"]) for a in A] + [str(d[a][0].get("nodes")) for a in A]) + " |")
    for a in A:
        for n, v in (("lp", d[a][2]), ("tree", d[a][3]), ("all", d[a][0]["time"])): S[n, a].append(v)
for n in ("lp", "tree", "all"):
    B = S[n, "off"]
    for a in A:
        X = S[n, a]; P = [(x, b) for x, b in zip(X, B) if x and b]
        if P: print(n, a, "平均", round(sum(x for x, _ in P) / len(P), 1), "比の幾何平均", round(math.exp(sum(math.log(x / b) for x, b in P) / len(P)), 3), "組", len(P))
