"""measure.py の結果の表: python tab.py 結果.jsonl [基準の腕 比べる腕]。秒・節は 2 本とも解けた組の幾何平均 (秒は +1、節は +10)、
下界は終わりの残りの隔たり |最適値 − 下界| で比べ、1 % より大きく違うときだけ良い・悪いと数える"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
V = {p: v["value"] for p, v in json.load(open(D.parents[1] / "analysis/rel240c_20261204/solu.json")).items() if v and v.get("kind") == "opt"}
R = [json.loads(l) for l in open(sys.argv[1])]; A, B = (sys.argv[2:4] + ["base", "1"])[:2] if len(sys.argv) > 3 else ("base", "1")
K = {}
for r in R: K.setdefault((r["cut"], r["th"], r["p"], r["seed"]), {})[r["arm"]] = r
ok = lambda r: r["status"] in ("optimal", "infeasible")
for g in sorted({k[:2] for k in K}):
    S = []; N = []; gd = bd = 0; sol = [0, 0]; wrong = 0
    print(f"== {'打ち切り値あり' if g[0] else '普通'} {g[1]}T ({A} → {B})")
    for k, v in sorted(K.items()):
        if k[:2] != g or A not in v or B not in v: continue
        a, b = v[A], v[B]; o = V.get(k[2]); m = ""
        for r in (a, b):
            if r["status"] in ("crash",) or (o is not None and not g[0] and r["status"] == "optimal" and abs(r["objective"] - o) > 1.01e-4 * max(1, abs(o))): wrong += 1; m += " ★" + r["status"]
        sol[0] += ok(a); sol[1] += ok(b)
        if ok(a) and ok(b): S.append(math.log((b["time"] + 1) / (a["time"] + 1))); N.append(math.log((b["nodes"] + 10) / (a["nodes"] + 10)))
        elif ok(a) != ok(b): gd += ok(b); bd += ok(a)
        elif o is not None and a["bound"] is not None and b["bound"] is not None:
            x, y = abs(o - a["bound"]), abs(o - b["bound"]); m += f" 残り {x:.6g} → {y:.6g}"
            if y < .99 * x: gd += 1; m += " 良"
            elif x < .99 * y: bd += 1; m += " 悪"
        q = (b.get("brrow") or "").split()
        print(f"{k[2]:20s} {k[3]:>2s} {a['status'][:7]:7s} {a['time'] or 0:6.1f}秒 {a['nodes']:>8} | {b['status'][:7]:7s} {b['time'] or 0:6.1f}秒 {b['nodes']:>8} 行で分けた {q[6] if q else '-'} 片側 {q[8] if q else '-'} 強 {q[10] if q else '-'}{m}")
    gm = lambda L: math.exp(sum(L) / len(L)) if L else float("nan")
    print(f"  解けた {sol[0]} → {sol[1]}、両方解けた {len(S)} 組の秒 {gm(S):.3f}・節 {gm(N):.3f}、下界か解けたかで 良 {gd}・悪 {bd}、誤り・異常 {wrong}")
