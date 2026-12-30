"""xocount.py の集計: python3 xocount_sum.py <出力.jsonl> [一覧に出す仕上げの秒の下限]
当方の段 (秒): 頂点選び = ipm_end→basis_end、押し出し = →megiddo_end、間 = →(双対の押し出し or 仕上げの始まり: 頂点の判定・修復)、双対 = →dual_megiddo_end、仕上げ = 残り。HiGHS は記録の time_crossover と押し出しの本数"""
import json, re, statistics as ss, sys
D = {}
for r in map(json.loads, open(sys.argv[1])): D.setdefault(r["p"], {})[r["arm"]] = r
lo = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0; T = []; bad = []
for p, d in D.items():
    if len(d) < 2: continue
    a, b = d["xo"], d["ipx"]; ev = a.get("ev", []); E = {}
    for k, v in ev: E[k] = v
    if "ipm_end" not in E: bad.append((p, a["st"], a.get("t"))); continue
    L = "\n".join(a["L"]); g = lambda pat, s=L: (float(m[1]) if (m := re.search(pat, s)) else None); t = a["t"]
    i0 = E.get("xo_ipm_start", 0); ie = E["ipm_end"]; be = E.get("basis_end", ie); me = E.get("megiddo_end", be); de = E.get("dual_megiddo_end")
    ce = E.get("cleanup_end", E.get("simplex_end", t)); rep = g(r"repair: .*?t=([\d.]+)s\Z") ; R = [float(x) for x in re.findall(r"CROSSOVER repair: (?:gave up|primal_infeas).*?t=([\d.]+)s", L)]; rp = sum(R)
    xo_all = max(ce, me) - ie; dual = 0.0; cl = max(ce - me, 0) - rp
    H = "\n".join(b["L"]); hx = g(r"info\.time_crossover\s+(\S+)", H); hx = hx if b["st"] == "Optimal" else None; hp = g(r"primal pushes required:\s+(\d+)", H); hd = g(r"dual pushes required:\s+(\d+)", H); hu = g(r"updates_crossover\s+(\d+)", H)
    T.append(dict(p=p, st=a["st"], t=t, ipm=ie - i0, xo=xo_all, vs=be - ie, push=me - be, rep=rp, cl=cl, sup=E.get("xo_leftover", 0), dp=E.get("xo_dual_megiddo_pushed", 0), nz=g(r"avg_nz=(\d+)"), m=g(r"CROSSOVER m=(\d+)"), pi=E.get("xo_primal_infeas"), di=E.get("xo_dual_infeas"), va="xo_vertex_accepted" in E, hst=b["st"], ht=b.get("t"), hx=hx, hp=hp, hd=hd, hu=hu, hs=b.get("it", [0])[0]))
ok = [x for x in T if x["st"] == "optimal"]; S = lambda k, X=T: sum(x[k] for x in X)
print("比べた問題", len(T), "解けた", len(ok), "内点法が終わらない・別の道", bad)
print("内点法の秒の和 %.0f、仕上げの和 %.0f (頂点選び %.0f・押し出し %.0f・修復 %.0f・その他と仕上げの単体 %.0f)" % tuple(S(k) for k in ("ipm", "xo", "vs", "push", "rep", "cl")))
fr = sorted(x["xo"] / max(x["xo"] + x["ipm"], 1e-9) for x in T); print("仕上げの割合 25・50・75・90%:", [round(fr[int(q * (len(fr) - 1))], 2) for q in (.25, .5, .75, .9)], "半分を超える問題", sum(f > .5 for f in fr))
print("頂点をそのまま採った", sum(x["va"] for x in T), " 修復が 1 秒以上", [(x["p"], round(x["rep"], 1)) for x in T if x["rep"] >= 1])
C = [x for x in ok if x["hx"] is not None and x["hst"] == "Optimal"]; print("どちらも解けて HiGHS の仕上げの秒がある", len(C), "和: 当方 %.0f HiGHS %.0f" % (S("xo", C), S("hx", C)), " 仕上げが HiGHS より 1 秒以上遅い", sum(x["xo"] > x["hx"] + 1 for x in C), "速い", sum(x["xo"] + 1 < x["hx"] for x in C))
print("| 問題 | 状態 | 内点法 | 仕上げ | 押し出し (本, 平均の非零/行) | 修復 | 単体ほか | 主/双対実行不能 | HiGHS の仕上げ (主/双対の本数, 入れ替え, 単体) |\n|---|---|---|---|---|---|---|---|---|")
f = lambda v: "-" if v is None else f"{v:.0f}"
for x in sorted(T, key=lambda x: -(x["xo"] - (x["hx"] or 0))):
    if x["xo"] >= lo: print(f"| {x['p']} | {x['st']} | {x['ipm']:.1f} | {x['xo']:.1f} | {x['push']:.1f} ({f(x['sup'])}, {f(x['nz'])}/{f(x['m'])}) | {x['rep']:.1f} | {x['cl']:.1f} | {f(x['pi'])}/{f(x['di'])} | {'-' if x['hx'] is None else round(x['hx'], 1)} ({f(x['hp'])}/{f(x['hd'])}, {f(x['hu'])}, {x['hs']}) {x['hst'] if x['hst'] != 'Optimal' else ''} |")
