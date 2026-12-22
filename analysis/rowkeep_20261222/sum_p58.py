#!/usr/bin/env python3
"""P58 の集計: def と t (`--rkd` で、再スタートのある 15 問を def / rkd (下書き、0926b0a8ac、res_p58r・res_p58r4*_Gm3w) に差し替えた表)。もとの説明:
P58 の集計: def と t (ENOMOTO_MIP_ROWKEEP=1、形 t) を 1T (種 1〜3) と 4T (種 1・2) で並べる (300 秒、版 ec7f03d696)。

- 1T: res_p58_Jhri (種 1)・res_p58_s2_H7if (種 2)・res_p58_s3_J2UA (種 3)、腕は cfg の def_t1 / rkt_t1。
- 4T: res_p58rk4_s0 (FMc3)・res_p58rk4_s1 (Gw2y)、腕は tag の p58rk4_def / p58rk4_rkt。
- 正しさ: scripts/miplib2017-v31.solu の値と、両腕の最適値を突き合わせる。
- 秒は (秒 + 10) の幾何平均 (時間切れは 300 秒のまま)。ノードの比は両腕とも解けた組の幾何平均。
使い方: python3 analysis/rowkeep_20261222/sum_p58.py
"""
import json, math, collections
from pathlib import Path

D = Path(__file__).resolve().parent
SOLU = {}
for l in open(D.parents[1] / "scripts/miplib2017-v31.solu"):
    a = l.split()
    if len(a) >= 3 and a[0] in ("=opt=", "=best="):
        SOLU[a[1]] = (a[0], float(a[2]))
import sys
FILES = {"1T": ["res_p58_Jhri.jsonl", "res_p58_s2_H7if.jsonl", "res_p58_s3_J2UA.jsonl"], "4T": ["res_p58rk4_s0.jsonl", "res_p58rk4_s1.jsonl", "res_p58rk4_s3_Gzxc.jsonl"]}
RKD = {"1T": ["res_p58r.jsonl"], "4T": ["res_p58r4_Gm3w.jsonl", "res_p58r4s3_Gm3w.jsonl"]}
R15 = {"30n20b8", "binkar10_1", "blend2", "blp-ar98", "drayage-25-23", "eil33-2", "mas74", "mas76", "mc11", "mik-250-20-75-4", "neos-911970", "roll3000", "supportcase26", "swath1", "timtab1"}
USE_RKD = "--rkd" in sys.argv


def arm(r):
    c = r.get("cfg") or r.get("tag", "")
    return "def" if "def" in c else ("t" if ("rkt" in c or "rkd" in c) else None)


for th, fs in FILES.items():
    d = {}
    for f in fs:
        for l in open(D / f):
            r = json.loads(l)
            a = arm(r)
            if a and not (USE_RKD and r["problem"] in R15):
                d[(r["problem"], int(r["seed"]), a)] = r["result"]
    if USE_RKD:
        for f in RKD[th]:
            for l in open(D / f):
                r = json.loads(l)
                a = arm(r)
                if a and r["problem"] in R15:
                    d[(r["problem"], int(r["seed"]), a)] = r["result"]
    keys = sorted({(p, s) for p, s, _ in d})
    keys = [k for k in keys if (k[0], k[1], "def") in d and (k[0], k[1], "t") in d]
    bad = []
    solved = collections.Counter()
    lt, ln, wins, loss, onlyd, onlyt, lbd, lbt = [], [], [], [], [], [], [], []
    for p, s in keys:
        a, b = d[(p, s, "def")], d[(p, s, "t")]
        for nm, x in (("def", a), ("t", b)):
            if x.get("status") == "optimal" and p in SOLU and SOLU[p][0] == "=opt=":
                v = SOLU[p][1]
                if abs(x["objective"] - v) > 1e-6 * max(1.0, abs(v)):
                    bad.append((p, s, nm, x["objective"], v))
            if x.get("status") not in ("optimal", "time_limit", "infeasible"):
                bad.append((p, s, nm, x.get("status")))
        sa, sb = a.get("status") == "optimal", b.get("status") == "optimal"
        solved["def"] += sa
        solved["t"] += sb
        ta, tb = min(a["time"], 300.0), min(b["time"], 300.0)
        x = math.log((tb + 10) / (ta + 10))
        lt.append(x)
        if sa and sb:
            ln.append(math.log(max(b["nodes"], 1) / max(a["nodes"], 1)))
            if ta + tb > 2 and (tb + 10) / (ta + 10) < 1 / 1.3:
                wins.append(f"{p} 種{s} {ta:.1f}→{tb:.1f}")
            if ta + tb > 2 and (tb + 10) / (ta + 10) > 1.3:
                loss.append(f"{p} 種{s} {ta:.1f}→{tb:.1f}")
        elif sa:
            onlyd.append(f"{p} 種{s} (def {ta:.1f})")
        elif sb:
            onlyt.append(f"{p} 種{s} (t {tb:.1f})")
        else:
            lo_is_min = True  # 下界の向き: 目的値と下界から判断
            ba, bb = a.get("bound"), b.get("bound")
            oa = a.get("objective")
            if isinstance(ba, (int, float)) and isinstance(bb, (int, float)) and abs(ba - bb) > 1e-6 * max(1, abs(ba)):
                mx = isinstance(oa, (int, float)) and oa < ba  # 最大化なら下界 (bound) が目的値より上
                better_t = (bb < ba) if mx else (bb > ba)
                (lbt if better_t else lbd).append(f"{p} 種{s} {ba:.6g}→{bb:.6g}")
    n = len(keys)
    print(f"== {th}{' (15 問は rkd)' if USE_RKD else ''}: 組 {n}、解けた数 def {solved['def']} / t {solved['t']}、誤答の候補 {bad if bad else 'なし'}")
    print(f"  (秒 + 10) の比の幾何平均 t/def {math.exp(sum(lt) / n):.3f} (全 {n} 組)、両方解けた {len(ln)} 組のノードの比 {math.exp(sum(ln) / len(ln)):.3f}")
    print(f"  t だけが解いた: {onlyt}")
    print(f"  def だけが解いた: {onlyd}")
    print(f"  t が 1.3 倍以上速い ({len(wins)}): {wins}")
    print(f"  t が 1.3 倍以上遅い ({len(loss)}): {loss}")
    print(f"  打ち切りで下界が t の方が良い ({len(lbt)}): {lbt}")
    print(f"  打ち切りで下界が def の方が良い ({len(lbd)}): {lbd}")
