"""python3 vbviol.py 点の置き場… : LP の点が破っている可変上下界 (.ours の VT の行) を分けて数え、行として足した時の下界の伸びを見る。
組ごとに一番破れているもの 1 本だけを残す。ア = 同じ (x, y) の 2 項の行が元からある (その行を置き換えれば行は増えない)、イ = 無い (足すと行が増える)。
伸びは「閉じた差の割合」で、今の候補の全部 (99・100・110) の上への上乗せと、何も足さない LP への伸びの両方。解があれば VT の全部を検査する。"""
import json, sys
import numpy as np
from pathlib import Path
from analyze import bound, highspy, model, parse_cut, read_lp
OPT = {}
for g in ("res_b.jsonl",):
    for r in map(json.loads, open(Path(__file__).with_name(g))):
        if "z0" in r: OPT[r["p"]] = r
_a = sys.argv; sys.argv = ["x"]; import table as T; sys.argv = _a  # noqa: E702
def one(d):
    p = Path(d).name.rsplit("_", 1)[0]; f = Path(d) / "b0"; rd = read_lp(f.with_suffix(".lp")); n = rd["n"]; base = []; V = {}; tot = [0] * 4
    two = {tuple(sorted(int(j) for j in r[2])) for r in rd["rows"][:rd["m"]] if len(r[2]) == 2}
    vt = []
    for l in open(f.with_suffix(".ours")):
        w = l.split()
        if w[0] == "VT":
            s, ub, c, y = map(int, w[1:5]); a, b, v = map(float, w[5:8]); tot[s] += 1; vt.append((s, ub, c, y, a, b))
            k = (ub, c, y)
            if k not in V or v > V[k][-1]: V[k] = (s, a, b, v)
        elif w[0] == "K" and w[1] in ("99", "100", "110"): k = parse_cut(w); base.append((k[5], k[6], k[7]))
    G = {"ア": [], "イ": []}; nsrc = {}
    for (ub, c, y), (s, a, b, v) in V.items():
        g = "ア" if tuple(sorted((c, y))) in two else "イ"; sg = 1.0 if ub else -1.0; e = g + ("二", "行", "探", "整")[s]
        G[g].append((np.array([c, y]), np.array([sg, -sg * a]), sg * b)); nsrc[e] = nsrc.get(e, 0) + 1
    h = model(rd); h.run(); z0 = h.getInfo().objective_function_value; bs = h.getBasis()
    r = dict(OPT.get(p, {}), **{k: rd[k] for k in ("obj", "off", "sg")}); r.update(z0=z0, A={"base": {"gain": 0.0}, "u.0": {"gain": 1e-9}})
    q = T.one({**r, "p": p}, False); D = None if q is None else 1e-9 / q["u"][0]
    def gain(c):
        if not c: return 0.0
        h.setBasis(bs); b = bound(h, c, 300); return None if b is None or b[0] is None else (b[0] - z0) / (D or 1)
    b0 = gain(base); o = {"今の候補": b0}
    for nm, c in (("ア", G["ア"]), ("イ", G["イ"]), ("両方", G["ア"] + G["イ"])):
        g1, g2 = gain(c), gain(base + c); o[nm] = (round(g1, 4) if g1 is not None else None, round(g2 - b0, 4) if None not in (g2, b0) else None)
    g = model(rd, rd["m"], True); g.setOptionValue("time_limit", 30.0); g.run(); bad = nc = 0
    if g.getInfo().primal_solution_status == 2:
        x = np.array(g.getSolution().col_value)
        for s, ub, c, y, a, b in vt: nc += 1; bad += (x[c] - a * x[y] - b) * (1 if ub else -1) > 1e-6 * max(1, abs(a), abs(b))
    print(json.dumps(dict(p=p, 差=D is not None, 破れた数=tot, 組=dict(ア=len(G["ア"]), イ=len(G["イ"])), 出どころ=nsrc, 伸び=o, 検査=nc, 違反=int(bad)), ensure_ascii=False), flush=True)
for d in sys.argv[1:]:
    try: one(d)
    except Exception as e: print(d, repr(e), flush=True)
