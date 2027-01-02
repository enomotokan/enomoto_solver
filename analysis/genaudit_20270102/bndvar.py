"""境界を締めた害の切り分け: 前処理の済んだ元の問題 A に、試作で締まった境界 (B との違い) を選んで入れた問題を作る。
python3 bndvar.py <A.mps> <B.mps> <出力の頭> <小さい刻み>  →  o (元) / t (締めたまま) / r (刻みに丸めた) / c・d (r のうち費用の小さい列だけ・大きい列だけ)
r の丸めは切り分けのための仮の値で、正しさは別に確かめる"""
import sys
def rd(f):
    c, lo, up, obj, sec = {}, {}, {}, None, ""
    for l in open(f):
        if l[0] != " ": sec = l.split()[0]; continue
        t = l.split()
        if sec == "ROWS" and t[0] == "N" and obj is None: obj = t[1]
        elif sec == "COLUMNS" and "'MARKER'" not in l:
            c.setdefault(t[0], 0.0)
            for r, v in zip(t[1::2], t[2::2]):
                if r == obj: c[t[0]] = float(v)
        elif sec == "BOUNDS":
            k, j, v = t[0], t[2], float(t[3]) if len(t) > 3 else 0.0
            if k in ("LO", "LI", "FX"): lo[j] = v
            if k in ("UP", "UI", "FX"): up[j] = v
            if k == "BV": up[j] = 1.0
            if k in ("MI", "FR"): lo[j] = float("-inf")
    return c, lo, up
def main(fa, fb, out, g):
    (c, la, ua), (_, lb, ub) = rd(fa), rd(fb); inf = float("inf")
    assert all(abs(ua.get(j, inf) - ub.get(j, inf)) <= 1e-9 or ua.get(j, inf) == ub.get(j, inf) for j in c), "上限も動いた問題は扱わない"
    T = {j: lb.get(j, 0.0) for j in c if lb.get(j, 0.0) > la.get(j, 0.0) + 1e-9}; R = {j: round(v / g) * g for j, v in T.items()}
    cs = sorted({c[j] for j in T}); V = {"o": {}, "t": T, "r": R}
    if len(cs) > 1: V["c"] = {j: v for j, v in R.items() if c[j] == cs[0]}; V["d"] = {j: v for j, v in R.items() if c[j] != cs[0]}
    for a, new in V.items():
        with open(f"{out}_{a}.mps", "w") as w:
            sec = ""; seen = False
            for l in open(fa):
                if l[0] != " ":
                    if l.startswith("ENDATA"):
                        if not seen: w.write("BOUNDS\n")
                        for j, v in new.items(): w.write(f" LO BND {j} {v!r}\n")
                    sec = l.split()[0]; seen |= sec == "BOUNDS"
                    assert not (seen and sec in ("SOS", "RANGES")), "BOUNDS が最後でない"
                elif sec == "BOUNDS" and l.split()[0] in ("LO", "LI", "MI") and l.split()[2] in new: continue
                elif sec == "BOUNDS" and l.split()[2] in new: assert l.split()[0] in ("UP", "UI"), l
                w.write(l)
        print(out.split("/")[-1], a, len(new), "最大のずれ", max((abs(T[j] - v) for j, v in new.items()), default=0))
main(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]))
