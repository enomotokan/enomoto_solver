"""A・B の判定の表: python3 final.py (bound.jsonl・ctl.jsonl・root.jsonl を読む)"""
import json, sys
from pathlib import Path
import tab
D = Path(__file__).resolve().parent; R = tab.rows(); rd = lambda f: [json.loads(l) for l in open(D / f)]
pre = {r["problem"]: r for r in rd("pre.jsonl")}
ref = json.load(open(D.parent / "rel240g_20261228/solu.json"))
rt = {r["problem"]: r for r in rd("root.jsonl")}; A = {}
for r in R.values():
    if "L0" not in r: continue
    g = max(r["gain0"] or 0, r["gain1"] or 0)
    if g >= .05 and g > A.get(r["problem"], (0,))[0]: A[r["problem"]] = (g, r["st"], r["g"])
print("ア (前処理の後の LP と最適値の差の閉じた %)。根 = 当方の根の終わりの下界で閉じた %、終 = 120 秒 1T の終わり"); w = []
for p, (g, k, G) in sorted(A.items(), key=lambda a: -a[1][0]):
    L = R[(p, "LP")]; off = pre[p]["offset"] or 0 if pre[p]["src"] == "ours" else 0; s = pre[p]["sense"]; q = rt.get(p, {}); f = lambda b: None if b is None else (s * b - off - L["L"]) / (L["opt"] - L["L"]); a, b = f(q.get("root_bound")), f(q.get("bound")); t = q.get("time"); solved = q.get("status") == "optimal"
    ov = a is not None and g > a + .05; w.append((p, G, a, ov, solved)); print(f"{p:30s} {k:7s} {G:3s} 構造 {100*g:5.1f} 根 {'—' if a is None else f'{100*a:5.1f}'} 終 {'—' if b is None else f'{100*b:5.1f}'} {q.get('status')} {t and round(t,1)} 秒 構造の秒 {R[(p,k)]['sec']} {'根を 5 点以上越える' if ov else ''}")
c = lambda S: {g: sum(x[1] == g for x in S) for g in ("28", "P58", "残り")}
print("ア 5%↑", len(A), c([(0, v[2]) for v in A.values()]), "| 根も 5 点以上越える", c([x for x in w if x[3]]), "| うち当方が 120 秒で解けない", c([x for x in w if x[3] and not x[4]]), [x[0] for x in w if x[3] and not x[4]], "根が不明", [x[0] for x in w if x[2] is None])
print("\nイ 対照 L の後 (各組、(i)(ii))。直接 = 構造だけが消した列の実数、残 = 対照の後"); B = {}
for q in rd("ctl.jsonl"):
    k = (q["problem"], q["st"]); r = R[k]; o = []
    for i in (0, 1):
        c_ = (q.get("ctl") or [None, None])[i]
        if c_ is None or r["e1"][i] is None: o.append(None); continue
        n = c_["struct"]; l2 = c_["L2"][0] if isinstance(c_["L2"], list) else 0; left = 0 if c_["all"] else (1 - c_["L1"] / max(1, c_["seen"])) * (1 - l2 / max(1, n)) if n else 0
        o.append((r["e1"][i], left * r["e1"][i], n, n / r["nint"], c_["L1"], c_["seen"], c_["L2"], c_["all"], left * n / r["nint"]))
    print(f"{k[0]:30s} {k[1]:7s} {r['g']:3s}", " | ".join("—" if x is None else f"前 {100*x[0]:5.1f} 後 {100*x[1]:5.1f} (実数だけ {100*x[8]:5.1f}) 列 {x[2]} L1 {x[4]}/{x[5]} L2 {x[6]}{' 全体が矛盾' if x[7] else ''}" for x in o), q.get("err", "")[-60:]); B.setdefault(k[0], [r["g"], [0, 0], [0, 0]])
    for i in (0, 1):
        if o[i]: B[k[0]][1][i] = max(B[k[0]][1][i], o[i][1]); B[k[0]][2][i] = max(B[k[0]][2][i], o[i][8])
for nm, t in (("広げた値", 1), ("実数だけ", 2)):
    for i, z in enumerate(("(i)", "(ii)")): T = {p: v for p, v in B.items() if v[t][i] >= .05}; print("イ 対照の後も 5%↑", nm, z, len(T), {g: sum(v[0] == g for v in T.values()) for g in ("28", "P58", "残り")}, sorted(T))
