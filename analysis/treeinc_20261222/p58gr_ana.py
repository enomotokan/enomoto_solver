#!/usr/bin/env python3
"""§12 の P58 の比べ (既定 対 GAP1=uwr) の集計。res_p58gr*.jsonl を読み、スレッド数 (札に _t4 があれば 4T)・種ごとに
解けた数・(秒+10) の相乗平均の比 gr/def (時間切れは 300 秒) と、問題で引き直す bootstrap の 95% 区間を出す。
種をまとめた比は (問題, 種) の比の相乗平均で、bootstrap は問題ごとにまとめて引き直す。札 x_ (追加の 3 問) は比に入れない。
  python3 p58gr_ana.py → p58gr.md"""
import glob, json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in sorted(glob.glob(str(D / "res_p58gr*.jsonl"))):
    for l in open(f):
        r = json.loads(l)
        if not r["tag"].startswith("p58_"): continue
        T = 4 if r["tag"].endswith("_t4") else 1
        arm = "gr" if "_gr" in r["tag"] else "def"
        R[(T, r["seed"], r["problem"], arm)] = (r["result"], Path(f).name)
def t(res): return min(res.get("time") or 300, 300) if res["status"] in ("optimal", "infeasible") else 300
def gm(x): return math.exp(sum(x) / len(x))
out = ["# §12 P58 の比べ (既定 対 GAP1=uwr、300 秒) の集計 (p58gr_ana.py が書く)", "",
       "比 = (gr 秒 + 10) / (def 秒 + 10) の相乗平均 (時間切れは 300 秒)。区間は問題で引き直す bootstrap (2000 回) の 2.5〜97.5%。", "",
       "| スレッド | 種 | 組 | 解けた def | 解けた gr | 比 gr/def | 95% 区間 | 1.3 倍より gr が遅い | 1.3 倍より gr が速い | 値の食い違い | 結果のファイル |",
       "|---|---|---|---|---|---|---|---|---|---|---|"]
random.seed(1)
def boot(byp):
    ps = list(byp); v = []
    for _ in range(2000):
        s = [x for p in random.choices(ps, k=len(ps)) for x in byp[p]]
        v.append(gm(s))
    v.sort(); return v[50], v[1949]
for T in (1, 4):
    pooled = {}
    seeds = sorted({k[1] for k in R if k[0] == T})
    for s in seeds:
        ps = sorted({k[2] for k in R if k[0] == T and k[1] == s and (T, s, k[2], "def") in R and (T, s, k[2], "gr") in R})
        byp = {}; sd = sg = slow = fast = mis = 0; files = set()
        for p in ps:
            (d, fd), (g, fg) = R[(T, s, p, "def")], R[(T, s, p, "gr")]; files |= {fd, fg}
            sd += d["status"] in ("optimal", "infeasible"); sg += g["status"] in ("optimal", "infeasible")
            if d["status"] == "optimal" and g["status"] == "optimal" and abs(d["objective"] - g["objective"]) > 1e-6 * max(1, abs(d["objective"])): mis += 1
            lr = math.log((t(g) + 10) / (t(d) + 10)); byp[p] = [lr]; pooled.setdefault(p, []).append(lr)
            slow += lr > math.log(1.3); fast += lr < -math.log(1.3)
        lo, hi = boot(byp)
        out.append(f"| {T}T | {s} | {len(ps)} | {sd} | {sg} | {gm([x[0] for x in byp.values()]):.3f} | {lo:.3f}〜{hi:.3f} | {slow} | {fast} | {mis} | {', '.join(sorted(files))} |")
    if pooled:
        lo, hi = boot(pooled)
        out.append(f"| {T}T | まとめ | {sum(len(v) for v in pooled.values())} | | | **{gm([x for v in pooled.values() for x in v]):.3f}** | {lo:.3f}〜{hi:.3f} | | | | |")
(D / "p58gr.md").write_text("\n".join(out) + "\n"); print("\n".join(out))
