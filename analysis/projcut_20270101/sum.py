"""まとめ: python3 sum.py [ana.jsonl]。線は README の 0 節。"""
import json, math, sys
from collections import Counter, defaultdict
from pathlib import Path
from probs import P58
D = Path(__file__).resolve().parent; SOL = {t[1]: float(t[2]) for t in map(str.split, open(D.parents[1] / "scripts/miplib2017-v31.solu")) if len(t) == 3 and t[0] in ("=opt=", "=best=")}  # 隙間を測るだけなので、最良値でもよい
R = [json.loads(l) for f in (sys.argv[1:] or [D / "ana.jsonl"]) for l in open(f)]; G = defaultdict(list)
for r in R: G[r["problem"]].append(r)
GAP = {p: abs(SOL[p] - g["lp0"]) for p, v in G.items() if p in SOL for g in [min(v, key=lambda r: r["k"])] if "lp0" in g}
print("隙間の分からない問題 (伸びの最大で割る)", [p for p in G if p not in GAP]); print("回", len(R), "飛ばした", Counter(r.get("skip", "")[:40] for r in R if r.get("skip")), "生が一致", Counter(r.get("match") for r in R if not r.get("skip")), "等式なしの回", sum(r.get("neq") == 0 for r in R))
med = lambda v: sorted(v)[len(v) // 2] if v else float("nan"); pc = lambda a, b: f"{100 * a / b:.1f}%" if b else "-"; ARMS = ("par", "eff", "both", "sham"); ok = {}
print("\n## 数え (等式のある問題、回をまとめた値)\n| 問題 | 回 | 等式/行 | 候補の組で 0.1 以上動く | 選びの組で 0.1 以上 | 実は同じ式なのに両方選んだ (生でも同じ) | 平行で捨てた / 射影では平行でない | 目的との余弦が 0.1 以上動く | ‖π‖/‖Pπ‖ の 10%・50%・90% | 効き目の順位相関 | 点数の順位相関 |\n|---|---|---|---|---|---|---|---|---|---|---|")
T = Counter(); per = defaultdict(list)
for p in sorted(G):
    g = [r for r in G[p] if not r.get("skip") and r["neq"] > 0]
    if not g: continue
    S = lambda k: sum(r[k] for r in g); rq = [med([r["ratio_q"][i] for r in g]) for i in (1, 2, 3)]; f = lambda k: med([r[k] for r in g if r.get(k) is not None])
    for k in ("pairs", "mv", "up03", "dn03", "same_p", "same_r", "ch_pairs", "ch_mv", "ch_same", "ch_same_r", "ch_p95", "rej_par", "rej_ok", "op_mv", "ncand", "K"): T[k] += S(k)
    per["mv"].append(S("mv") / max(S("pairs"), 1)); per["re"].append(f("rho_eff")); per["rs"].append(f("rho_score")); per["same"].append(S("ch_same") > S("ch_same_r")); per["op"].append(S("op_mv") / S("ncand")); per["rej"].append(S("rej_ok") / S("rej_par") if S("rej_par") else float("nan"))
    print(f"| {p} | {len(g)} | {g[0]['neq']}/{g[0]['m0']} | {pc(S('mv'), S('pairs'))} | {pc(S('ch_mv'), S('ch_pairs'))} | {S('ch_same')} ({S('ch_same_r')}) | {S('rej_par')} / {S('rej_ok')} | {pc(S('op_mv'), S('ncand'))} | {rq[0]:.2f}・{rq[1]:.2f}・{rq[2]:.2f} | {f('rho_eff'):.3f} | {f('rho_score'):.3f} |")
print("\n合計", dict(T)); print("問題の中央値: 動く組 %.3f、目的 %.3f、効き目の相関 %.3f、点数の相関 %.3f、捨てたうち平行でない %.3f、同じ式を両方選んだ問題 %d / %d" % (med(per["mv"]), med(per["op"]), med([v for v in per["re"] if v == v]), med([v for v in per["rs"] if v == v]), med([v for v in per["rej"] if v == v]), sum(per["same"]), len(per["same"])))
for h, step in (("1 回分", 0), ("続き 3 回分", 2)):
    print(f"\n## 下界の伸び ({h})\n| 問題 | 組 | 回 | 生 (隙間の%) | 平行度だけ | 効き目だけ | 両方 | 偽薬 |\n|---|---|---|---|---|---|---|---|"); W = {a: [0, 0, 0] for a in ARMS}; L = {a: [] for a in ARMS}; n = 0; WG = {a: [0, 0] for a in ARMS}
    for p in sorted(G):
        g = [r for r in G[p] if r.get("match") and r["neq"] > 0 and r.get("z0") is not None and all(len(r.get("z_" + a, [])) > step and r["z_" + a][step] is not None for a in ("raw",) + ARMS)]
        if not g: continue
        n += 1; d = {a: sum(r["z_" + a][step] - r["z0"] for r in g) for a in ("raw",) + ARMS}; tol = 1e-6 * max(1, abs(g[0]["z0"])) ; e = max(d["raw"], 0)
        gap = GAP.get(p, 0); tiny = p in GAP and gap <= tol; gap = gap if gap > tol else max(1e-9, max(abs(v) for v in d.values()), tol); row = []
        for a in ARMS:
            x, y = max(d[a], 0), e; q = math.log((x / gap + 1e-3) / (y / gap + 1e-3)); L[a].append(0.0 if tiny else q); t = 2
            if abs(d[a] - d["raw"]) > tol: t = 0 if x >= 1.05 * y else 1 if y >= 1.05 * x else 2
            W[a][t] += 1; row.append(f"{x / y:.3f}{'○' if t == 0 else '×' if t == 1 else ''}" if y > tol else ("0" if x <= tol else "生は 0") + ("○" if t == 0 else ""))
            if abs(x - y) / gap > 1e-3 and t < 2: WG[a][t] += 1
        print(f"| {p} | {'P58' if p in P58 else '負け'} | {len(g)} | {100 * e / gap:.2f} | " + " | ".join(row) + " |")
    print(f"\n問題 {n}"); 
    for a, j in zip(ARMS, ("平行度だけ", "効き目だけ", "両方", "偽薬")): print(f"{j}: 勝ち {W[a][0]} 負け {W[a][1]} 引き分け {W[a][2]}、比 {math.exp(sum(L[a]) / max(n, 1)):.4f}、隙間の 0.1% 以上の差だけ: 勝ち {WG[a][0]} 負け {WG[a][1]}")
