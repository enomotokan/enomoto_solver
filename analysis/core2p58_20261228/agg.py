#!/usr/bin/env python3
"""README 2 節の線で集計する。python3 agg.py"""
import gzip, json, math, random
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent; T = defaultdict(dict); R = {}; Q = ("x1", "q1", "q2"); TL = 300.0; bad = 0; Z = defaultdict(list)
opt = {w[1]: float(w[2]) for w in map(str.split, open(D / "../instsets_20261203/raw/miplib2017-v37.solu")) if w and w[0] == "=opt=" and len(w) > 2}
opt["binkar10_1"] = 6742.200024  # v37 の表は 6741.38002 だが、HiGHS (許容誤差 1e-9)・ENOMOTO・v29 の表がこの値で一致する
def sense(p):
    """最大化なら -1 (元の MPS の OBJSENSE か、始めの方の MAX の行)"""
    with open(D.parents[1] / ".miplib_cache" / f"{p}.mps", errors="ignore") as h: t = h.read(4000).upper()
    return -1 if "OBJSENSE" in t and "MAX" in t.split("OBJSENSE", 1)[1][:40] else 1
SG = {p: sense(p) for p in json.load(open(D / "../lcggain_20261208/p58.json"))}
for f in D.glob("res_*.jsonl"):
    for l in open(f):
        d = json.loads(l); _, a, q = d["tag"].split("_"); p = d["problem"].removesuffix("_" + q); r = d["result"]; ok = r.get("status") in ("optimal", "infeasible"); R[p, q, a] = r
        T[p, q][a] = min(r["time"], TL) if ok else TL; T[p, q][a + "ok"] = ok
        if r.get("status") not in ("optimal", "time_limit", "infeasible"): print("異常", d["tag"], d["problem"], r); bad += 1
        if d["wall"] > TL + 60: print("固まり?", d["tag"], d["problem"], d["wall"], "秒")
        o = opt.get(p); b = r.get("bound")
        if o is not None and b is not None and (b - o) * SG.get(p, 1) > 1e-4 * max(1, abs(o)): print("下界が最適値を越える", d["tag"], p, b, o); bad += 1
        if ok: Z[p].append((r.get("objective"), r["status"], a, q))
for p, z in Z.items():
    for v, st, a, q in z:
        o = opt.get(p)
        if o is not None and (st == "infeasible" or abs(v - o) > 2e-4 * max(1, abs(o))): print("表の最適値と違う", p, a, q, st, v, o); bad += 1
    if len({s for _, s, *_ in z}) > 1: print("状態の不一致", p, z); bad += 1
def st(p):
    f = D / f"logs/c2_14eh_x1_{p}_s1_ours.log.gz"; return f.exists() and "MIP: CORE2: start" in gzip.open(f, "rt").read()
P = sorted({p for (p, q), d in T.items() if "def" in d and "14eh" in d}); made = {p for p in P if st(p)}
L = {p: {q: math.log((T[p, q]["14eh"] + 10) / (T[p, q]["def"] + 10)) for q in Q if {"def", "14eh"} <= T[p, q].keys()} for p in P}
def show(n, S):
    if not S: return
    m = [sum(L[p].values()) / len(L[p]) for p in S]; r = random.Random(1); b = sorted(math.exp(sum(r.choices(m, k=len(m))) / len(m)) for _ in range(4000))
    k = [(p, q) for p in S for q in L[p]]; print(f"{n}: {len(S)} 問 {len(k)} 組 比 {math.exp(sum(m) / len(m)):.3f} [{b[100]:.3f}, {b[3899]:.3f}] 解けた {sum(T[x]['defok'] for x in k)} → {sum(T[x]['14ehok'] for x in k)}")
show("全部", P); show("役あり", sorted(made)); show("役なし", [p for p in P if p not in made])
for q in Q:
    v = [L[p][q] for p in P if q in L[p]]
    if v: print(f"  {q}: {len(v)} 組 {math.exp(sum(v) / len(v)):.3f}")
print("異常・誤答", bad)
for n, a, b in (("解けなくなった", "def", "14eh"), ("解けるようになった", "14eh", "def")): print(n, [(p, q) for p in P for q in L[p] if T[p, q][a + "ok"] and not T[p, q][b + "ok"]])
for n, S in (("役あり", made), ("役なし", set(P) - made)):
    v = [math.log((R[p, q, "14eh"]["nodes"] + 10) / (R[p, q, "def"]["nodes"] + 10)) for p in S for q in L[p] if all(R[p, q, a].get("nodes") is not None for a in ("def", "14eh"))]
    u = [math.log((R[p, q, "14eh"]["nodes"] + 10) / (R[p, q, "def"]["nodes"] + 10)) for p in S for q in L[p] if not T[p, q]["defok"] and not T[p, q]["14ehok"]]
    if v: print(f"ノード数の比 {n}: 全部 {math.exp(sum(v) / len(v)):.3f} ({len(v)} 組)" + (f"、両方時間切れ {math.exp(sum(u) / len(u)):.3f} ({len(u)} 組)" if u else ""))
for p in sorted(P, key=lambda p: -abs(sum(L[p].values()) / len(L[p])))[:20]:
    print(f"  {'役' if p in made else '  '} {p:26s} {math.exp(sum(L[p].values()) / len(L[p])):.2f} ", " ".join(f"{q}:{T[p, q]['def']:.1f}→{T[p, q]['14eh']:.1f}" + ("" if T[p, q]["defok"] and T[p, q]["14ehok"] else f"(下界 {R[p, q, 'def'].get('bound')}→{R[p, q, '14eh'].get('bound')})") for q in L[p]))
