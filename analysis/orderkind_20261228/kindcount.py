"""種類の粗さの比べ: 精密化 0・1・2 回、係数を型 (符号・1 か・整数か) で見る形と値のまま見る形で、種類の数 ÷ 頂点の数を数える。
python3 kindcount.py 問題.mps ... (精密化は隣の (色, 係数) の集合だけを見る。重なりの数は次数の段に入れてあるので見ない)"""
import math, os, sys
for src in sys.argv[1:]:
    sec = None; integ = False; ent = {}; it = {}; ty = {}; obj = None; bd = {}
    for l in open(src):
        if l[:1] not in " \t\n": sec = l.split()[0]; continue
        t = l.split()
        if not t: continue
        if sec == "ROWS":
            if t[0] == "N": obj = obj or t[1]
            else: ty[t[1]] = t[0]
        elif sec == "COLUMNS":
            if "'MARKER'" in l: integ = "'INTORG'" in l; continue
            it[t[0]] = integ
            for i in range(1, len(t) - 1, 2): ent.setdefault(t[0], []).append((t[i], float(t[i + 1])))
        elif sec == "BOUNDS": bd.setdefault(t[2], []).append((t[0], t[3] if len(t) > 3 else ""))
    lg = lambda d: round(math.log2(d)) if d else -1
    typ = lambda v: (v > 0, abs(v) == 1, v == int(v)); out = []
    for f in (typ, lambda v: v):
        R = {r: [] for r in ty}; C = {}; cc = {}
        for c, e in ent.items():
            C[c] = [(r, f(v)) for r, v in e if r in R]; o = [v for r, v in e if r == obj]
            for r, v in C[c]: R[r].append((c, v))
            b = tuple(sorted((k, v if f is not typ else (v in ("0", "1", "0.0", "1.0") and float(v))) for k, v in bd.get(c, [])))
            cc[c] = hash((it[c], b, lg(len(C[c])), f(o[0]) if o else 0))
        rc = {r: hash((ty[r], lg(len(R[r])), frozenset(v for _, v in R[r]))) for r in ty}
        for k in range(3):
            if k:
                cc, rc = ({c: hash((cc[c], frozenset((rc[r], v) for r, v in C[c]))) for c in C}, {r: hash((rc[r], frozenset((cc[c], v) for c, v in R[r]))) for r in R})
            out.append((len(set(cc.values())) + len(set(rc.values()))) / (len(cc) + len(rc)))
    print(os.path.basename(src)[:-4], *(f"{x:.4f}" for x in out), flush=True)
