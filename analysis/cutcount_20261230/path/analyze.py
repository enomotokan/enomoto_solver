"""python3 analyze.py 出力の置き場 [並列=3] → res.jsonl (続きから)。1 つの点 (.lp・.highs・.ours) ごとに、腕と種ごとのカットの本数・深さ・非零・足した行の数と、
写しの LP に全部足した時の下界を出す。LP は highspy (双対単体)。正しさ: 書き出した問題 (元の行だけ) を HiGHS で 20 秒解いた解を、全部のカットが切らないかを見る。"""
import json, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np
import highspy
from highspy import HighsLp, HighsVarType, MatrixFormat
D = Path(__file__).resolve().parent; WT = D.parents[2]
LIM = 900.0  # 1 点の集計の上限 (秒)。判定に使う腕を先に測る
F = float
def parse_cut(w):
    nb = int(w[5]); q = 6 + 2 * nb
    base = None; rhs = F(w[q]); k = int(w[q + 1]); r = w[q + 2:q + 2 + 2 * k]
    return int(w[1]), int(w[2]), int(w[3]), int(w[4]), base, np.array(r[0::2], dtype=np.int32), np.array(r[1::2], dtype=float), rhs
def model(rd, m=None, ints=False):
    n, rows = len(rd["lo"]), rd["rows"][:m]
    lp = HighsLp(); lp.num_col_ = n; lp.num_row_ = len(rows); lp.col_cost_ = rd["c"]; lp.col_lower_ = rd["lo"]; lp.col_upper_ = rd["up"]
    lp.row_lower_ = np.array([r[0] for r in rows]); lp.row_upper_ = np.array([r[1] for r in rows])
    lp.a_matrix_.format_ = MatrixFormat.kRowwise; lp.a_matrix_.num_col_ = n; lp.a_matrix_.num_row_ = len(rows)
    lp.a_matrix_.start_ = np.concatenate([[0], np.cumsum([len(r[2]) for r in rows])]).astype(np.int32)
    lp.a_matrix_.index_ = np.concatenate([r[2] for r in rows]) if rows else np.zeros(0, np.int32); lp.a_matrix_.value_ = np.concatenate([r[3] for r in rows]) if rows else np.zeros(0)
    if ints: lp.integrality_ = [HighsVarType.kInteger if t == 1 else HighsVarType.kContinuous for t in rd["t"]]
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.passModel(lp); return h
def read_lp(f):
    lo, up, t, x, c, rows = [], [], [], [], [], []
    for l in open(f):
        w = l.split()
        if w[0] == "N": n, nr, m, obj, off, sg = int(w[1]), int(w[2]), int(w[3]), F(w[4]), F(w[5]), F(w[6])
        elif w[0] == "C": lo.append(F(w[1])); up.append(F(w[2])); t.append(int(w[3])); x.append(F(w[4])); c.append(F(w[5]))
        elif w[0] == "R": k = int(w[4]); rows.append((F(w[1]), F(w[2]), np.array(w[5:5 + 2 * k:2], dtype=np.int32), np.array(w[6:6 + 2 * k:2], dtype=float)))
    return dict(n=n, m=m, obj=obj, off=off, sg=sg, lo=np.array(lo), up=np.array(up), t=t, x=np.array(x), c=np.array(c), rows=rows)
def bound(h, cuts, tl=300):
    """cuts を足して解き、外して基底を戻す"""
    if not cuts: return None
    nr = h.getNumRow(); st = np.concatenate([[0], np.cumsum([len(c[0]) for c in cuts])[:-1]]).astype(np.int32)
    ix = np.concatenate([c[0] for c in cuts]); va = np.concatenate([c[1] for c in cuts])
    h.addRows(len(cuts), np.full(len(cuts), -highspy.kHighsInf), np.array([c[2] for c in cuts]), len(ix), st, ix, va)
    h.setOptionValue("time_limit", h.getRunTime() + tl); h.run(); ok = h.getModelStatus() == highspy.HighsModelStatus.kOptimal
    v = h.getInfo().objective_function_value if ok else None; na = None
    if ok: a = np.array(h.getSolution().row_value[nr:]); na = int(np.sum(a > np.array([c[2] for c in cuts]) - 1e-6))
    h.deleteRows(len(cuts), np.arange(nr, nr + len(cuts), dtype=np.int32)); return v, na
def one(f):
    f = Path(f); stem = f.with_suffix(""); T0 = time.time(); prob, pt = f.parent.name.rsplit("_", 1)
    rd = read_lp(f); r = dict(p=prob, pt=pt, stem=stem.name, n=rd["n"], m=rd["m"], mr=len(rd["rows"]), obj=rd["obj"], off=rd["off"], sg=rd["sg"], impl=sum(t == 2 for t in rd["t"]), cont=sum(t == 0 for t in rd["t"]))
    S = {}; info = []
    for fn in (stem.with_suffix(".highs"), stem.with_suffix(".ours")):
        if not fn.exists(): r["miss"] = fn.suffix; continue
        big = fn.stat().st_size > 5e8  # 大きすぎる点は種 0 と対照 (100・110 の種 1) だけを読む (メモリのため)。印を残す
        if big: r["big"] = True
        for l in open(fn):
            if big and l[0] == "K":
                q = l.split(None, 3)
                if q[2] != "0" and (q[1], q[2]) not in (("100", "1"), ("110", "1")): continue
            w = l.split()
            if w[0] == "K": k = parse_cut(w); S.setdefault((k[0], k[1]), []).append(k)
            elif w[0] in "SI": info.append(l.strip())
    r["info"] = info
    h = model(rd); h.setOptionValue("time_limit", 900.0); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: raise RuntimeError("LP が 900 秒で解けない")
    z0 = h.getInfo().objective_function_value; r["z0"] = z0; basis = h.getBasis()
    # 既知の解
    g = model(rd, rd["m"], True); g.setOptionValue("time_limit", 20.0); g.run(); i = g.getInfo(); sol = np.array(g.getSolution().col_value) if i.primal_solution_status == 2 else None
    r["mip"] = i.objective_function_value if sol is not None else None; r["mipbound"] = i.mip_dual_bound; g = None
    x = rd["x"]; bad = 0; nchk = 0; A = {}
    def add(name, ks, chk=True):
        nonlocal bad, nchk
        if not ks: A[name] = dict(n=0, gain=0.0); return
        eff = []; nz = []; act = 0
        for k in ks:
            nr = np.linalg.norm(k[6]); eff.append((k[6] @ x[k[5]] - k[7]) / max(nr, 1e-12)); nz.append(len(k[5]))
            if chk and sol is not None:
                nchk += 1; ac = k[6] @ sol[k[5]]
                if ac > k[7] + 1e-6 * max(1, abs(k[7]), np.max(np.abs(k[6]))): bad += 1
        late = time.time() - T0 > LIM
        if late: r["skip"] = r.get("skip", []) + [name]  # 上限を過ぎた腕は下界を測らない (検査だけする)
        h.setBasis(basis); b = None if late else bound(h, [(k[5], k[6], k[7]) for k in ks])
        A[name] = dict(n=len(ks), gain=None if b is None or b[0] is None else b[0] - z0, tight=b and b[1], eff=float(np.mean(eff)), effmax=float(np.max(eff)), nz=float(np.mean(nz)), step=float(np.mean([k[3] for k in ks])))
    J = lambda *q: [k for a in q for k in S.get(a, [])]  # noqa: E731
    add("99.0", J((99, 0))); add("99+H", J((99, 0), (1, 0)), False); add("99+OO", J((99, 0), (100, 1), (110, 1)), False); add("99+116", J((99, 0), (116, 0)), False)
    add("99+113", J((99, 0), (113, 0)), False); add("now", J((100, 0), (110, 0)), False)
    for (a, s), ks in sorted(S.items(), key=lambda q: (q[0][1], q[0][0])):
        if (a, s) != (99, 0): add(f"{a}.{s}", ks)
    for a in (0, 1):
        for s in range(3):
            if (a, s) in S: add(f"{a}nm.{s}", [k for k in S[a, s] if k[2] == 0], False)
    add("99+O", J((99, 0), (103, 0), (107, 0)), False); add("99+117", J((99, 0), (117, 0)), False)
    r.update(A=A, bad=bad, nchk=nchk, sec=time.time() - T0); return r
def safe(f):
    try: return one(f)
    except Exception as e: return dict(p=Path(f).parent.name, stem=Path(f).stem, err=repr(e))
if __name__ == "__main__":
    R = Path(sys.argv[1]); out = R / "res.jsonl"; done = {(json.loads(l)["p"], json.loads(l).get("pt"), json.loads(l)["stem"]) for l in open(out)} if out.exists() else set()
    fs = [str(f.with_suffix(".lp")) for f in sorted(R.glob("*/*.ours"), key=lambda f: f.stat().st_size) if (*f.parent.name.rsplit("_", 1), f.stem) not in done]
    with Pool(int(sys.argv[2]) if len(sys.argv) > 2 else 3, maxtasksperchild=1) as P:
        for r in P.imap_unordered(safe, fs):
            with open(out, "a") as o: o.write(json.dumps(r) + "\n")
            print(r["p"], r.get("pt"), r["stem"], r.get("err") or f"{r['sec']:.0f}s bad {r['bad']}/{r['nchk']}", flush=True)
