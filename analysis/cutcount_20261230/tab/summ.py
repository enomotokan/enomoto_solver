"""集計: python summ.py res.jsonl [線 0.01] → 点ごとの表。閉じた差の分母は 最適値 − (a) の LP。上乗せ L = C+G+L − C+G など。"""
import sys, json
rs = [json.loads(l) for l in open(sys.argv[1])]; TH = float(sys.argv[2]) if len(sys.argv) > 2 else 0.01; q = lambda v, f=".3f": "-" if v is None else format(v, f)
med = lambda v: sorted(v)[len(v) // 2] if v else None
for pt in "ab":
    X = [r for r in rs if r["pt"] == pt]; ok = [r for r in X if "arm" in r]; T = []; print(f"\n## 点 ({pt}): 測れた {len(ok)}、測れない {len(X) - len(ok)}: " + " ".join(f"{r['p']}[{r['err'][:40]}]" for r in X if "arm" not in r))
    for r in ok:
        if r["zstar"] is None: continue
        g = r["zstar"] * r["sense"] - r["off_a"] - r["base"]
        if g <= 1e-7 * max(1, abs(r["zstar"])): continue
        # b の点の LP の値は再開で定数がずれるので、その点の定数で元の値に直す。閉じた差は 1 で頭打ち
        z = lambda v: None if v is None or r["z0"] is None else min(1.0, (v + r["off"] - r["off_a"] - r["base"]) / g)
        a = {k: z(v["z"]) if v["ok"] else None for k, v in r["arm"].items()}; z0 = z(r["z0"]); lim = [k for k, v in r["arm"].items() if not v["ok"]]; d = lambda u, v: None if a[u] is None or a[v] is None else a[u] - a[v]
        T.append(dict(p=r["p"], z0=z0, C=None if a["C"] is None else a["C"] - z0, G=d("C+G", "C"), L=d("C+G+L", "C+G"), R=d("C+G+R", "C+G"), RL=d("C+G+R+RL", "C+G+R"), LR=d("C+G+L+R+RL", "C+G"), all=d("C+G+L+R+RL", "C"), lim=lim, r=r))
    print(f"差のある {len(T)} 問。平均の閉じた差: " + " ".join(f"{k} {sum(t[k] or 0 for t in T) / max(1, sum(t[k] is not None for t in T)):.4f}({sum(t[k] is not None for t in T)})" for k in ("z0", "C", "G", "L", "R", "RL", "LR", "all")))
    for k in ("G", "L", "R", "RL", "LR", "all"): print(f"  {k}: ≥0.01 {sum((t[k] or 0) >= 0.01 for t in T)} 問、≥0.03 {sum((t[k] or 0) >= 0.03 for t in T)}、≥0.1 {sum((t[k] or 0) >= 0.1 for t in T)}、≤-0.01 {sum((t[k] or 0) <= -0.01 for t in T)}")
    print("問題 | 始め | C | +G | +L | +R | +RL | L+R+RL | 今との差 | 連続列/列 | 本数 C/G/L/R/RL | 非零 C/G/L/R | 入れ替え/行 | 秒/行 L | 時間切れの腕")
    for t in sorted(T, key=lambda t: -(t["LR"] or 0)):
        if max(t["LR"] or 0, t["L"] or 0, t["R"] or 0) < TH: continue
        r = t["r"]; s = r["st"]; print(" | ".join([t["p"]] + [q(t[k]) for k in ("z0", "C", "G", "L", "R", "RL", "LR", "all")] + [f"{r['ncont']}/{r['n']}", f"{r['nC']}/" + "/".join(str(s[k]["n"]) for k in ("G", "L", "R", "RL")), f"{r['nnzC']:.0f}/" + "/".join(f"{s[k]['nnz']:.0f}" for k in "GLR"), f"{s['L']['piv'] / max(1, s['L']['rows']):.1f}", f"{s['L']['sec'] / max(1, s['L']['rows']):.3f}", ",".join(t["lim"])]))
    L = [r["st"]["L"] for r in ok if r["st"]["L"]["rows"]]; print("L: 行 1 本の入れ替え 中央値", q(med([s["piv"] / s["rows"] for s in L]), ".2f"), "解き (FTRAN・BTRAN)", q(med([s["solves"] / s["rows"] for s in L]), ".1f"), "秒", q(med([s["sec"] / s["rows"] for s in L]), ".4f"), "深くなった割合", q(sum(s["deeper"] for s in L) / max(1, sum(s["rows"] for s in L))), "効き目の比", q(med([s["effratio"] for s in L if s["effratio"]])), "時間で切れた問題", sum(s["rows"] < s["of"] for s in L))
    R = [r["st"]["R"] for r in ok if r["st"]["R"]["n"]]; print("R: カットの出た問題", len(R), "縮みの比", q(med([s["shrink"] for s in R])), "秒", q(med([s["sec"] for s in R])))
    for k in "LR":
        w = [(r["st"][k], r["st"]["G"]) for r in ok if r["st"][k]["n"] and r["st"]["G"]["n"]]; print(f"{k}/G の非零の比 中央値", q(med([x["nnz"] / y["nnz"] for x, y in w])), "係数の幅 中央値", q(med([x["dyn"] for x, _ in w]), ".0f"), "G", q(med([y["dyn"] for _, y in w]), ".0f"))
    V = [(r["p"], k, v) for r in ok for k, v in r.get("viol", {}).items() if v[0]]; print("検査:", sum("viol" in r for r in ok), "問で解あり、式", sum(r["st"][k]["n"] for r in ok if "viol" in r for k in ("G", "L", "R", "RL")), "本、違反", V)
