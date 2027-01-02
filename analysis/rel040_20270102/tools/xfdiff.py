"""xf.py の結果を比べる: xfdiff.py <置き場>。ファイル名は <版>_<型>_<種>_<スレッド>.jsonl。どの走の解も、整数の列を丸めて元の式に入れ、行・境界の破れ (相対ではなく 1 + |右辺| で割った値) が
1e-6 以下のものだけを「使える解」とする。種ごとに全部の走の使える解で一番良い値を基準にし、次の走を挙げる: 基準より 1e-6 (相対) を超えて悪いのに最適・使える解があるのに解なし・返した解が使えない・打ち切り。"""
import collections, glob, json, math, os, sys
from xf import gen, INF
D = collections.defaultdict(dict); n = collections.Counter(); bad = collections.defaultdict(list)
for f in sorted(glob.glob(sys.argv[1] + "/*.jsonl")):
    v, t, s0, th = os.path.basename(f)[:-6].split("_")
    for l in open(f): r = json.loads(l); D[t, r["s"]][v, int(th)] = r; n[v, t, int(th)] += 1
inf = opt = 0
for (t, sd), W in sorted(D.items()):
    R, c, lb, ub, I = gen(t, sd); best = None; E = {}
    for k, r in W.items():
        if r["x"] is None: continue
        x = [float(round(a)) if i else a for a, i in zip(r["x"], I)]; e = max([0.0] + [max(a - b, b - d) / (1 + abs(b)) for a, b, d in zip(lb, x, ub)])
        for q, a, b in R:
            s = math.fsum(float(u) * y for u, y in zip(q, x)); e = max(e, (a - s) / (1 + abs(a)) if a > -INF else 0, (s - b) / (1 + abs(b)) if b < INF else 0)
        z = math.fsum(float(u) * y for u, y in zip(c, x)); E[k] = (e, z)
        if e <= 1e-6 and (best is None or z < best[0]): best = (z, k, e)
    inf += best is None; opt += best is not None
    for k, r in W.items():
        st = r["st"].lower(); why = None
        if st == "optimal":
            if E[k][0] > 1e-6: why = f"解が式を破る {E[k][0]:.1e}"
            elif abs(r["v"] - E[k][1]) > 1e-5 * max(1, abs(r["v"])): why = f"値 {r['v']} が解の値 {E[k][1]} と違う"
            elif r["v"] > best[0] + 1e-6 * max(1, abs(best[0])): why = f"最適と答えた値 {r['v']}、もっと良い解 {best[0]} ({best[1]}、破れ {best[2]:.1e})"
        elif "infeasible" in st and "unbounded" not in st:
            if best: why = f"解なしと答えた、解 {best[0]} ({best[1]}、破れ {best[2]:.1e})"
        elif "unbounded" in st:
            if {a["st"].lower() for a in W.values()} - {r["st"].lower(), "unbounded", "primal infeasible or unbounded", "infeasible_or_unbounded"}: why = f"非有界の答えが割れる {r['st']}"
        else: why = "打ち切り " + r["st"]
        if why: bad[k[0], t, k[1]].append((sd, why))
print(f"種 {len(D)} (解あり {opt}、解なし {inf})")
for k in sorted(n): print(k, n[k], "走、挙がった走", len(bad[k])); [print("   ", *b) for b in bad[k][:25]]
