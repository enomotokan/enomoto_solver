"""root.py の結果の表: python rsum.py 出力.jsonl 腕 g12.txt → 段の伸び (閉じた差)、根の終わりの下界、手間の比"""
import json, os, re, sys
D = os.path.dirname(os.path.abspath(__file__)); X = {(d["p"], d["a"]): d for d in map(json.loads, open(sys.argv[1]))}; arm = sys.argv[2]; g12 = [l.split()[0] for l in open(sys.argv[3])]
B = {}
for l in open(D + "/../tab/res.jsonl"):
    r = json.loads(l)
    if r["pt"] == "a" and "arm" in r and r["zstar"] is not None: B[r["p"]] = (r["base"] + r["off_a"], r["zstar"] * r["sense"], r["sense"])
med = lambda v: sorted(v)[len(v) // 2] if v else None; F = lambda v, f=".4f": "-" if v is None else format(v, f)  # noqa: E731
print("問題 | 止まった理由 | 回 | 段の終わり | 段の前の閉じた差 | 段 1 の伸び | 段 2 の伸び | 根の終わりの差 (切→入) | 段の手間/ループの手間 | 全体の手間の比 | 当たり\n" + "|".join(["---"] * 11)); W = []
for p in dict.fromkeys(k[0] for k in X):
    a, b = X.get((p, "-")), X.get((p, arm))
    if not a or not b or "err" in a or "err" in b: print(p, "| 失敗", (b or a or {}).get("err", "")[-80:]); continue
    st = [x for x in b["st"] if "TABSTAGE:" in x]; m = [re.search(r"loop stop (\w+), restarts (\d+), (\d+) rounds, stop \((.*?)\), (\d+) cuts, obj (\S+) -> (?:(\S+) -> )?(\S+) \(loop from (\S+)\), work (\S+) \(loop ([^,]+),", x) for x in st]; m = [x for x in m if x]
    z = B.get(p); cl = lambda v: None if v is None or z is None or abs(z[1] - z[0]) < 1e-9 else min(1.0, (v - z[0]) / (z[1] - z[0]))  # noqa: E731
    if z is None or abs(z[1] - z[0]) < 1e-9: cl = lambda v: None  # noqa: E731
    g1 = g2 = o0 = None; w = lw = 0.0
    if m:
        o0 = cl(float(m[0][6])); g1 = g2 = 0.0
        for x in m:
            u, v, t = cl(float(x[6])), cl(float(x[7] or x[8])), cl(float(x[8])); g1 += (v - u) if u is not None else 0; g2 += (t - v) if u is not None else 0; w += float(x[10]); lw += float(x[11])
    e = lambda d: cl(d["bound"] * z[2]) if z and d["bound"] is not None else None  # noqa: E731
    tk = b["tk"] / a["tk"] if a.get("tk") and b.get("tk") else None; hit = p in g12
    W.append(dict(p=p, hit=hit, g=(g1 or 0) + (g2 or 0), tk=tk, ran=bool(m), w=w / lw if lw else None, e=(e(a), e(b))))
    why = m[0][1] if m else ";".join(re.search(r"loop stop (\w+)", x)[1] for x in st if "loop stop" in x); print(" | ".join([p, why, "/".join(x[3] for x in m) or "-", "/".join(x[4] for x in m) or "-", F(o0), F(g1), F(g2), F(e(a)) + "→" + F(e(b)), F(w / lw if lw else None, ".2f"), F(tk, ".3f"), "*" if hit else ""]))
H = [r for r in W if r["hit"]]; N = [r for r in W if r["g"] < 0.001 and r["tk"]]
print(f"\n当たる組 {len(H)} 問: 段が動いた {sum(r['ran'] for r in H)}、0.01 以上伸び {sum(r['g'] >= .01 for r in H)}。全体 {len(W)} 問: 動いた {sum(r['ran'] for r in W)}、0.01 以上 {sum(r['g'] >= .01 for r in W)}、伸びなかった {len(N)} 問の全体の手間の比の中央値 {F(med([r['tk'] for r in N]), '.3f')} 最大 {F(max([r['tk'] for r in N], default=None), '.3f')}")
