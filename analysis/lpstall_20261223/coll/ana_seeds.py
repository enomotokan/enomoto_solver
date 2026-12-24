"""lpstall coll (FMjE): 5 問 × 種 1〜5 × 切・入。種 1 は res_pd_FMjE.jsonl、種 2〜5 は res_pd_seeds_FMjE.jsonl。
問題ごとに秒 (時間切れは上限)・照合で捨てた A・双対の反復・1 反復あたりの秒 (= 解いた秒 / 双対の反復)・(秒 + 10) の相乗平均の比 入/切 を出す。python3 ana_seeds.py"""
import gzip, json, math, re
R = {}
for f in ("res_pd_FMjE.jsonl", "res_pd_seeds_FMjE.jsonl"):
    for l in open(f):
        r = json.loads(l); R[(r["tag"], r["problem"], r["seed"])] = (r["result"], r["tl"])
pp = re.compile(r"PRICEDROP: pivot check failures (\d+) \(polish (\d+)\), dual solves with a failure (\d+), small rho rows kept (\d+)")
pi = re.compile(r"RANGECHK: dual simplex iterations (\d+)")
def lg(t, p, s):
    a = it = None
    for l in gzip.open(f"logs/{t}_{p}_s{s}_ours.log.gz", "rt", errors="replace"):
        m = pp.search(l)
        if m: a = int(m.group(1)) + int(m.group(2))
        m = pi.search(l)
        if m: it = int(m.group(1))
    return a, it
P = ["drayage-100-12", "neos-4260495-otere", "neos-631517", "g200x740", "neos-3072252-nete"]
print("| 問題 | 種 | 切 秒 | 入 秒 | 入 捨てた A+B | 双対の反復 切 / 入 | 1 反復の µs 切 / 入 |")
print("|---|---|---|---|---|---|---|")
summ = []
for p in P:
    lr = []
    for s in range(1, 6):
        if ("on", p, s) not in R or ("off", p, s) not in R: continue
        (x, tl), (y, _) = R[("off", p, s)], R[("on", p, s)]
        sx = x["time"] if x["status"] in ("optimal", "infeasible") else tl
        sy = y["time"] if y["status"] in ("optimal", "infeasible") else tl
        a0, i0 = lg("off", p, s); a1, i1 = lg("on", p, s)
        lr.append(math.log((sy + 10) / (sx + 10)))
        us = lambda t, i: f"{1e6 * t / i:.1f}" if i else "-"
        print(f"| {p} | {s} | {sx:.1f}{'' if x['status'] == 'optimal' else ' TL'} | {sy:.1f}{'' if y['status'] == 'optimal' else ' TL'} | {a1} | {i0} / {i1} | {us(x['time'], i0)} / {us(y['time'], i1)} |")
    summ.append((p, len(lr), math.exp(sum(lr) / len(lr)), sum(1 for v in lr if v > 0)))
print()
for p, n, g, slow in summ: print(f"- {p}: {n} 種、比 入/切 {g:.3f} (入が遅い種 {slow})")
