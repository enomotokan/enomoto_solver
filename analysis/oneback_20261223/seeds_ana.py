#!/usr/bin/env python3
"""種 3〜10 (res_seeds_FVQq.jsonl、sd_pre / sd_post) と種 1・2 (tonight4 の n4_pre / n4_post) の、問題ごとの post/pre の比べ。
秒は (秒 + 10) の相乗平均の比、区間は種で引き直す bootstrap。ノード数は (ノード + 1) の相乗平均の比。"""
import json, math, random, statistics as st
P = ["timtab1", "mc11", "swath1", "noswot", "mik-250-20-75-4", "eil33-2"]
R = {}
def ld(f, pre, post):
    for l in open(f):
        r = json.loads(l)
        if r["problem"] not in P or r["tag"] not in (pre, post): continue
        x = r["result"]; tl = r.get("tl", 300)
        t = min(x.get("time") or tl, tl) if x.get("status") in ("optimal", "infeasible") else tl
        R.setdefault((r["problem"], r["seed"]), {})["pre" if r["tag"] == pre else "post"] = (t, x.get("nodes") or 0)
ld("res_seeds_FVQq.jsonl", "sd_pre", "sd_post")
for f in ["../tonight4_20261223/res_t1_A_GU3W.jsonl", "../tonight4_20261223/res_t1_B_FKBv.jsonl"]:
    ld(f, "n4_pre", "n4_post")
random.seed(1)
def gm(xs): return math.exp(sum(xs) / len(xs))
print("| 問題 | 種 | 秒の比 post/pre [95%] | ノードの比 | post が速い / 遅い (5% 超) | pre の秒の種のばらつき (幾何標準偏差) | post の同 | 種 1・2 だけの秒の比 |")
print("|---|---|---|---|---|---|---|---|")
for p in P:
    ss = sorted(s for (q, s), v in R.items() if q == p and "pre" in v and "post" in v)
    lt = [math.log((R[(p, s)]["post"][0] + 10) / (R[(p, s)]["pre"][0] + 10)) for s in ss]
    ln = [math.log((R[(p, s)]["post"][1] + 1) / (R[(p, s)]["pre"][1] + 1)) for s in ss]
    bs = sorted(gm(random.choices(lt, k=len(lt))) for _ in range(2000))
    fast = sum(1 for x in lt if x < -math.log(1.05)); slow = sum(1 for x in lt if x > math.log(1.05))
    sd = lambda a: math.exp(st.pstdev([math.log(R[(p, s)][a][0] + 10) for s in ss]))
    e12 = [x for s, x in zip(ss, lt) if s in (1, 2)]
    print(f"| {p} | {len(ss)} | {gm(lt):.3f} [{bs[50]:.3f}, {bs[1949]:.3f}] | {gm(ln):.3f} | {fast} / {slow} | {sd('pre'):.2f} | {sd('post'):.2f} | {gm(e12):.3f} |" if e12 else f"| {p} | {len(ss)} | {gm(lt):.3f} | - |")
