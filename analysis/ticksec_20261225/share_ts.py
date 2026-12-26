"""段の秒の割合が csd → csdl でどう動いたかの表。python3 share_ts.py 結果.jsonl [--tag t1x300] [--each]
TKSCAN の行 tk の [回数, 正味の秒, 正味の手間, …] の 2 番目 (正味の CPU 秒) を下の組に分ける。根の LP は result.root_lp_time で、
その分を双対の組から引く (`dual` には根の LP・カットの後・木・ダイブの LP が混ざるので、引いた残りは「木などの LP」)。
割合は問題ごとの (組の秒 ÷ 全部の組の和) の平均。1 秒未満の問題は除く。"""
import json, sys, math
A = sys.argv[1:]; TAG = A[A.index("--tag") + 1] if "--tag" in A else "t1x300"
G = ["根の LP", "分離", "解探し", "強分枝", "LCG", "木などの LP", "ほか"]
HEUR = ("alns", "fj2", "localmip", "pre1t_fj", "RENS", "RINS", "rens", "rins", "dive", "LP face", "ZI", "zi", "rounding", "shifting", "int shifting",
        "interior rounding", "randomized", "simple", "feasibility", "shift", "local search", "lmip", "fj")
def grp(k):
    if k.startswith("s:"): return "解探し"
    if k == "branch" or k.startswith("b:"): return "強分枝"
    if k in ("lcg", "prelcg"): return "LCG"
    if k == "separate" or k.startswith("root_cuts"): return "分離"
    if k in ("dual", "lp", "primal", "dse", "ipm", "ipm_fac", "ipm_sol", "crossover") or k.startswith("ipm"): return "木などの LP"
    if k.startswith(HEUR): return "解探し"
    return "ほか"
def split(r):
    s = dict.fromkeys(G, 0.0)
    for k, v in r["tk"].items():
        if isinstance(v, list) and len(v) >= 3 and isinstance(v[1], (int, float)): s[grp(k)] += v[1]
    q = min(r["result"].get("root_lp_time") or 0.0, s["木などの LP"]); s["木などの LP"] -= q; s["根の LP"] += q
    return s
R = {}
for r in map(json.loads, open(A[0])):
    if r["tag"].endswith(TAG) and r.get("tk"): R.setdefault((r["problem"], r["seed"]), {})[r["tag"].split("_")[0]] = r
R = {k: v for k, v in R.items() if len(v) == 2 and min(sum(split(x).values()) for x in v.values()) >= 1}
S = {k: {t: split(x) for t, x in v.items()} for k, v in R.items()}
fr = lambda s, g: 100 * s[g] / sum(s.values())
print(f"{len(R)} 組\n\n| 段 | csd の割合 % | csdl の割合 % | 差 | 秒の和 csd | 秒の和 csdl |\n|---|---|---|---|---|---|")
for g in G:
    a, b = (sum(fr(v[t], g) for v in S.values()) / len(S) for t in ("def", "csdl"))
    print(f"| {g} | {a:.1f} | {b:.1f} | {b-a:+.1f} | {sum(v['def'][g] for v in S.values()):.0f} | {sum(v['csdl'][g] for v in S.values()):.0f} |")
if "--each" in A:
    print("\n| 問題 | 種 | 秒 | ノード数 | " + " | ".join(G) + " |\n|" + "---|" * (4 + len(G)))
    lr = lambda v: math.log((v["csdl"]["result"]["time"] + 10) / (v["def"]["result"]["time"] + 10))
    for k, v in sorted(R.items(), key=lambda x: -lr(x[1])):
        x, y = v["def"]["result"], v["csdl"]["result"]
        print(f"| {k[0]} | {k[1]} | {x['time']:.0f}→{y['time']:.0f} | {x['nodes']}→{y['nodes']} | " + " | ".join(f"{fr(S[k]['def'],g):.0f}→{fr(S[k]['csdl'],g):.0f}" for g in G) + " |")
