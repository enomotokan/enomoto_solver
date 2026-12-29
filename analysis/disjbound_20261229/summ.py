"""res.jsonl の集計: python summ.py [res.jsonl]  → 表 (問題ごと) と分布。A_k = (min(L_k, 最適) − z) / (最適 − z)"""
import json, sys
from pathlib import Path
import statistics as st
D = Path(__file__).resolve().parent; PR = json.loads((D / "problems.json").read_text()); R = [json.loads(l) for l in open(D / (sys.argv[1] if len(sys.argv) > 1 else "res.jsonl"))]
T1 = {}  # 1T で 600 秒の普通の求解 (rel240g、別の台)
for f in sorted((D.parent / "rel240g_20261228").glob("res_s*.jsonl")):
    for r in map(json.loads, open(f)):
        if r["solver"] == "ours" and r["th"] == 1 and r["perm"] == 0 and r["gap"] == 1e-4: T1[r["problem"]] = r
def series(r, mode):
    k = r["root"][-1]["restarts"]; return [x for x in r["leaf"] if x["restarts"] == k and x["mode"] == mode], next((x for x in r["end"] if x["restarts"] == k and x["mode"] == mode), None)
rows, none = [], []
for r in R:
    if not r["root"]: none.append((r["problem"], r["status"])); continue
    z, opt, b = r["root"][-1]["z"], r["opt"], r["root"][-1]; G = opt - z; q = dict(p=r["problem"], z=z, opt=opt, frac=b["nfrac"], rit=b["lp_iters"], rt=b["t"], G=G)
    if G <= 1e-6 * max(1, abs(opt)): none.append((r["problem"], "差なし")); continue
    for mode in ("own", "opt"):
        S, e = series(r, mode)
        for k in (4, 16, 64):
            h = next((x for x in S if x["live"] >= k), None)
            if h is None and e and e["why"] in ("closed", "integral"): h = dict(e, lb=e["lb"] if e["lb"] is not None else opt); full = True
            else: full = h is not None
            # k 個に届かずに止まったら、届いた所までの値 (下からの値) に印を付ける
            if h is None and S: h = S[-1]
            q[mode, k] = (max(0.0, (min(h["lb"], opt) - z) / G), h["iters"], h["t"], full, h["live"]) if h else None
        q[mode, "why"] = e["why"] if e else "-"
    t = T1.get(r["problem"]); q["tree"] = (t["time"] if t["status"] == "optimal" else 600.0, t["status"], t["nodes"]) if t else None; rows.append(q)
rows.sort(key=lambda q: -(q["own", 64] or [0])[0]); f = lambda v: "-" if v is None else f"{100 * v[0]:.2f}{'' if v[3] else f'({v[4]})'}"
print("| 問題 | 群 | 小数の列 | 根の反復 | own 4 | own 16 | own 64 | opt 64 | 64 葉の反復 ÷ 根 | 64 葉の秒 ÷ 普通の 1T の秒 | 普通の 1T |\n|---|---|---|---|---|---|---|---|---|---|---|")
for q in rows:
    o = q["own", 64]; g = "".join(c for c, k in (("P", "P"), ("M", "M"), ("C", "copt")) if q["p"] in PR[k])
    print(f"| {q['p']} | {g} | {q['frac']} | {q['rit']} | {f(q['own', 4])} | {f(q['own', 16])} | {f(o)} | {f(q['opt', 64])} | " + (f"{o[1] / max(q['rit'], 1):.2f}" if o else "-") + " | " + (f"{o[2] / q['tree'][0]:.3f} | {q['tree'][1]} {q['tree'][0]:.0f}s {q['tree'][2]}" if o and q["tree"] else "- | -") + " |")
print("\n測れない・根で終わった:", none)
B = (0.001, 0.01, 0.03, 0.10, 0.30)
for mode in ("own", "opt"):
    for k in (4, 16, 64):
        v = [q[mode, k][0] for q in rows if q[mode, k]]; c = [sum(1 for x in v if lo <= x < hi) for lo, hi in zip((-1,) + B, B + (9,))]
        print(mode, k, "問題", len(v), "<0.1%・<1%・<3%・<10%・<30%・≥30%:", c, f"中央値 {100 * st.median(v):.2f}% 平均 {100 * st.mean(v):.2f}%", "k 個に届いた", sum(q[mode, k][3] for q in rows if q[mode, k]))
for name, sel in (("P", PR["P"]), ("M", PR["M"]), ("COPT", PR["copt"])):
    v = [q["own", 64][0] for q in rows if q["own", 64] and q["p"] in sel]; print(name, len(v), "A64 >= 10%:", sum(x >= .1 for x in v), f"中央値 {100 * st.median(v):.2f}%" if v else "")
b = [q for q in rows if q["own", 64] and q["own", 64][0] >= .1]
print("A64 >= 10% の問題", len(b), "うち 64 葉の反復 <= 根の反復", sum(q["own", 64][1] <= q["rit"] for q in b), "/ 1T 600 秒で未解決", sum(1 for q in b if q["tree"] and q["tree"][1] != "optimal"))
v = [q["own", 64][1] / max(q["rit"], 1) for q in rows if q["own", 64]]; print(f"64 葉の反復 ÷ 根の反復: 中央値 {st.median(v):.2f}, 1 以下 {sum(x <= 1 for x in v)}/{len(v)}")
