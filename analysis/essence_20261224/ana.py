"""本質的かを見る比べの集計: python3 ana.py res_*.jsonl
- 札 es_{A,B,p,b,w,h}。秒は時間切れなら上限 (300)。比は (秒 + 10) の相乗平均。
- 候補の比 = 候補 / 土台 (土台は A と B の (秒 + 10) の相乗平均)。揺れの物差しは B / A (同じ設定の 2 回。HEAD5 の指示で B ÷ A)。
- (問題, 種) の組は同じ台で続けて回したものだけ (同じファイルの中) で組む。問題ごとに種を平均し、問題で引き直す bootstrap の 95% (1 万回、種 1)。
- 「58 問に直した比」は、働かない問題を 1 と数えて 58 問で割る。
- 問題ごとの表: 候補 / 土台、B / A、種ごとの候補 / 土台。"""
import json, math, random, sys, statistics
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if (f, r["problem"], r["seed"]) in R and r["tag"].split("_", 1)[1] in R[(f, r["problem"], r["seed"])]: continue  # 二重は先のものを使う
        arm = r["tag"].split("_", 1)[1]; x = r["result"]; ok = x.get("status") == "optimal"
        R.setdefault((f, r["problem"], r["seed"]), {})[arm] = (x.get("time") if ok else r["tl"], ok, x.get("nodes"), x.get("objective"))
def boot(v):
    random.seed(1); n = len(v); bs = sorted(math.exp(sum(random.choice(v) for _ in range(n)) / n) for _ in range(10000))
    return bs[250], bs[9749]
lg = lambda t: math.log(t + 10)
for cand in ("p", "b", "w", "h"):
    P = {}; AB = {}; sol = [0, 0, 0]; bad = 0
    for (f, p, s), d in R.items():
        if not all(a in d for a in ("A", "B", cand)): continue
        base = (lg(d["A"][0]) + lg(d["B"][0])) / 2
        P.setdefault(p, {})[s] = lg(d[cand][0]) - base; AB.setdefault(p, []).append(lg(d["B"][0]) - lg(d["A"][0]))
        sol[0] += d["A"][1]; sol[1] += d["B"][1]; sol[2] += d[cand][1]
        if d["A"][1] and d[cand][1] and abs(d["A"][3] - d[cand][3]) > 1e-6 * max(1, abs(d["A"][3])): bad += 1
    if not P: continue
    v = [sum(S.values()) / len(S) for S in P.values()]; ab = [sum(x) / len(x) for x in AB.values()]
    lo, hi = boot(v); alo, ahi = boot(ab)
    print(f"== {cand}: {len(P)} 問、組 {sum(len(S) for S in P.values())}、解けた A {sol[0]} / B {sol[1]} / {cand} {sol[2]}、誤答 {bad}")
    print(f"  {cand} / 土台: {math.exp(sum(v)/len(v)):.3f} [{lo:.3f}, {hi:.3f}]、中央値 {math.exp(statistics.median(v)):.3f}、58 問に直す {math.exp(sum(v)/58):.3f}")
    print(f"  B / A: {math.exp(sum(ab)/len(ab)):.3f} [{alo:.3f}, {ahi:.3f}]、問題ごとの |log B/A| の中央値 {math.exp(statistics.median([abs(x) for x in ab])):.3f}")
    for p in sorted(P, key=lambda p: -sum(P[p].values()) / len(P[p])):
        print(f"    {p:22s} {math.exp(sum(P[p].values())/len(P[p])):6.2f}  B/A {math.exp(sum(AB[p])/len(AB[p])):5.2f}  種: " + " ".join(f"{s}:{math.exp(x):.2f}" for s, x in sorted(P[p].items())))
