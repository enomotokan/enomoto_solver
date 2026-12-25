"""unitcal_7 1T の段ごとの秒 (当方は種 1〜8、HiGHS は種 1〜4) と、腕どうしの比。"""
import gzip, json, math, random, re
from statistics import mean
R = {}
for f in ("res_ver.jsonl", "res_back.jsonl", "res_conf.jsonl"):
    for r in map(json.loads, open(f)): R[r["tag"], r["seed"]] = r["result"]
def log(t, s, k): return gzip.open(f"logs_ab/{t}_unitcal_7_s{s}_{k}.log.gz", "rt").read()
def ours(t, s):
    x, T = log(t, s, "ours"), R[t, s]["time"]
    f = lambda p: float(re.findall(p, x)[-1])
    fin, start = f(r"finish done \(([\d.]+)s\)"), f(r"solve returned Optimal after ([\d.]+)s") - f(r"finish done \(([\d.]+)s\)")
    lp0 = float(re.search(r"solving the root LP \(([\d.]+)s\)", x)[1]); lp1 = float(re.search(r"root LP [\d.e+-]+ \(\d+ iters, ([\d.]+)s\)", x)[1])
    cut1 = float(re.search(r"ROOTLCG: after the root heuristics.*?, ([\d.]+)s\)", x)[1]) if "ROOTLCG: after the root heuristics" in x else float("nan")
    h1 = float(re.search(r"after root heuristics: incumbent .*?\(([\d.]+)s\)", x)[1])
    L = [l for l in x.splitlines() if re.match(r"MIP: +[\d.]+s nodes ", l)][-1]
    g = lambda k: float(re.search(k + r" ([\d.]+)", L)[1])
    sb, nc, lp = g("sb_secs"), f(r"node cut secs ([\d.]+) final"), f(r"LP secs ([\d.]+) sep")
    tr = R[t, s]["trace"] if R[t, s].get("trace") else None
    tree = fin - h1
    return dict(前処理=start + lp0, 根のLP=lp1 - lp0, 根のカット=cut1 - lp1, 根の解探し=h1 - cut1, 木=tree, 木のLP=lp, 木のカット=nc, 木の強分枝=sb, 木のその他=tree - lp - nc - sb, 残り=T - fin - start, 全体=T,
                最適解の時刻=start + float(re.search(r"MIP: +([\d.]+)s nodes .* ub 1.96355582e7", x)[1]), ノード=R[t, s]["nodes"], LP反復=f(r"node LPs .*?iters (\d+)"))
def highs(s):
    x = log("highs", s, "highs"); rows = [l for l in x.splitlines() if re.search(r"^ .*%.*[\d.]+s$", l)]
    sec = lambda l: float(re.search(r"([\d.]+)s$", l)[1])
    proc0 = [l for l in rows if re.match(r"^ [A-Za-z]? +0 ", l) or re.match(r"^ +0 ", l)]
    T = R["highs", s]["time"]; f = lambda p: float(re.search(p, x)[1])
    lp1 = sec(rows[1]); r1 = sec(proc0[-1]); t0 = sec(rows[0])
    return dict(前処理=t0, 根のLP=lp1 - t0, 根のカットと解探し=r1 - lp1, 木=T - r1, 全体=T, サブMIP計=f(r"\(Solve\)[\s\S]*?subMIP time \[calls\] = ([\d.]+)"), ノード=R["highs", s]["nodes"], LP反復全部=f(r"LP iterations +(\d+)"), 最適解の時刻=sec(next(l for l in rows if l.split()[-7] == "19635558.24402")))
def show(name, D):
    print(name, {k: round(mean(d[k] for d in D), 2 if k == "根のLP" else 1) for k in D[0]})
for ss in (range(1, 5), range(1, 9)):
    for t in ("old", "tip"): show(f"{t} 種{ss[0]}-{ss[-1]} 平均", [ours(t, s) for s in ss])
show("highs 種1-4 平均", [highs(s) for s in range(1, 5)])
for s in range(1, 5): print("  highs", s, highs(s))
def cmp(a, b, ss):
    d = [math.log(R[a, s]["time"] / R[b, s]["time"]) for s in ss]; rnd = random.Random(1)
    B = sorted(mean(rnd.choices(d, k=len(d))) for _ in range(20000))
    print(f"{a}/{b} 種{list(ss)}: {math.exp(mean(d)):.3f} [{math.exp(B[500]):.3f}, {math.exp(B[19499]):.3f}] 遅い {sum(x > 0 for x in d)}/{len(d)}  ノード比 {math.exp(mean(math.log(R[a, s]['nodes'] / R[b, s]['nodes']) for s in ss)):.3f}")
cmp("tip", "old", range(1, 9)); cmp("tip", "old", range(5, 9)); cmp("mid", "old", range(1, 5)); cmp("tip", "mid", range(1, 5))
for a in ("b_rmb50", "b_misc0", "b_all0"):
    cmp(a, "tip", (5, 6, 7, 8)); cmp(a, "tip", (1, 4, 5, 6, 7, 8)); cmp(a, "old", (1, 4, 5, 6, 7, 8))
cmp("tip", "highs", range(1, 5)); cmp("old", "highs", range(1, 5))
