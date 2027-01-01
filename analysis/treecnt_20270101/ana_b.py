"""B の集計: python3 ana_b.py [種の札]。同じ手間 (ticks) での閉じた割合と、同じ下界までのノード数・手間。線は README 0 節。"""
import gzip, json, re, sys
from common import D, V
from probs import ALL, GROUP
sfx = sys.argv[1] if len(sys.argv) > 1 else ""; ARMS = ["x2", "x4", "inf", "all"]
R = {(r["problem"], r["arm"]): r for r in map(json.loads, open(D / "b.jsonl"))}
def traj(a, p):
    f = D / "traj" / f"{a}_{p}.txt.gz"; T = []
    for l in gzip.open(f, "rt") if f.exists() else []:
        g = lambda k: re.search(rf"\b{k} (\S+)", l)
        try: T.append(dict(k=float(g("ticks")[1]), lb=float(g("lb")[1]), ub=float(g("ub")[1]), n=int(g("nodes")[1]), ck=float(g("cutticks")[1]), lk=float(g("lpticks")[1]), ema=float(g("ema")[1]), rs=float(g("rsum")[1]), rc=float(g("rcnt")[1]), rows=int(g("rows")[1]), ts=int(g("ts rounds")[1])))
        except (TypeError, ValueError): pass
    # 木の中の再スタートで数えが 0 に戻る: 手間とノードを通しにする
    o = on = 0.0
    for i in range(1, len(T)):
        if T[i]["k"] + o < T[i - 1]["k"]: o = T[i - 1]["k"] - T[i]["k"] if T[i]["k"] < T[i - 1]["k"] else o
        if T[i]["n"] + on < T[i - 1]["n"]: on = T[i - 1]["n"] - T[i]["n"]
        T[i]["k"] += o; T[i]["n"] += on
    b = -float("inf")
    for t in T: b = max(b, t["lb"]); t["lb"] = b
    return T
def at(T, k, key="lb"): return next((t[key] for t in reversed(T) if t["k"] <= k), T[0][key])
print("| 問題 | 群 | def のノード | 分離の手間 / 全体 (def) | 効いた割合・1 回の伸び (def) | 閉じた割合 def → x2・x4・inf・all (同じ手間、%) | 同じ下界までのノードの比 | 同じ下界までの手間の比 |\n|---|---|---|---|---|---|---|---|"); W = {a: ([], [], [], []) for a in ARMS}
for p in ALL:
    A = {a: traj(a + sfx, p) for a in ["def"] + ARMS}; T = A["def"]
    if len(T) < 2: print(f"| {p} | {GROUP[p]} | 木に入らない・すぐ終わる | {R.get((p, 'def' + sfx), {}).get('result', {}).get('status')} | | | | |"); continue
    z0, ub = T[0]["lb"], T[0]["ub"]; ok = {a: R.get((p, a + sfx), {}).get("result", {}).get("status") in ("optimal", "infeasible") for a in A}; c = lambda v: max(0.0, min(1.0, (v - z0) / max(ub - z0, 1e-12)))
    for a in A:
        if ok[a] and A[a]: t = dict(A[a][-1]); t["lb"] = ub; t["k"] *= 1.0001; A[a].append(t)
    d = T[-1]; cl, nr, kr = [], [], []
    for a in ARMS:
        B = A[a]
        if len(B) < 2: cl.append("—"); nr.append("—"); kr.append("—"); continue
        k = min(T[-1]["k"], B[-1]["k"]); x, y = c(at(T, k)), c(at(B, k)); cl.append(f"{100 * x:.1f}→{100 * y:.1f}")
        if y - x >= 0.05: W[a][0].append(p)
        if x - y >= 0.05: W[a][1].append(p)
        t = min(T[-1]["lb"], B[-1]["lb"]); i, j = next(t_ for t_ in T if t_["lb"] >= t - 1e-9 * abs(t)), next(t_ for t_ in B if t_["lb"] >= t - 1e-9 * abs(t)); nr.append(f"{j['n'] / max(1, i['n']):.2f}" if c(t) > 0.001 else "—"); kr.append(f"{j['k'] / i['k']:.2f}" if c(t) > 0.001 else "—")
        q = j["k"] / i["k"]
        if c(t) > 0.001 and q <= 0.9: W[a][2].append(p)
        if c(t) > 0.001 and q >= 1.1: W[a][3].append(p)
    print(f"| {p} | {GROUP[p]} | {d['n']:.0f}{' 済' if ok['def'] else ''} | {100 * d['ck'] / d['k']:.1f}% | {d['ema']:.2f}・{100 * d['rs'] / max(1, d['rc']):.1f}% ({d['rc']:.0f} 回) | {' '.join(cl)} | {' '.join(nr)} | {' '.join(kr)} |")
for a in ARMS: print(f"\n{a}: 5 点以上良い {len(W[a][0])} {W[a][0]}\n  5 点以上悪い {len(W[a][1])} {W[a][1]}\n  同じ下界までの手間が 1 割以上減 {len(W[a][2])} {W[a][2]}\n  1 割以上増 {len(W[a][3])} {W[a][3]}")
