"""つり合いの行と矛盾のカットだけを、既定の根のカットが終わった LP に足し続ける。
python3 balloop.py 置き場 balc.so 出力.jsonl 秒 腕,.. 問題...   腕: s1 (S が 1 列だけ = 伝播による係数の締めで得られる分)、mf (最大流で選ぶ S)"""
import sys, json, time, ctypes as C, multiprocessing as mp
from blk import *
from hull import solu
def sep(lib, s, x, single, tl, cap=300000):
    a = s.a; n, m = a["n"], a["m"]; p = lambda v, t: v.ctypes.data_as(C.POINTER(t)); K = 200002; Z = 20000000
    if not hasattr(s, "csr"): s.csr = (np.cumsum([0] + [len(c) for c, v in s.R]).astype(np.int32), np.concatenate([c for c, v in s.R]).astype(np.int32), np.concatenate([v for c, v in s.R]).astype(float)); s.ii = s.isint.astype(np.uint8); s.use = np.ones(m, np.uint8); s.buf = (np.zeros(K, np.int32), np.zeros(Z, np.int32), np.zeros(Z), np.zeros(K), np.zeros(K, np.int32), np.zeros(8))
    os_, oi, ov, rh, rw, st = s.buf; b = [np.ascontiguousarray(q, dtype=float) for q in (s.lb, s.ub, s.rl, s.ru, x)]; I, D, U = C.c_int, C.c_double, C.c_ubyte
    k = lib.balc(n, m, p(s.csr[0], I), p(s.csr[1], I), p(s.csr[2], D), p(b[0], D), p(b[1], D), p(b[2], D), p(b[3], D), p(s.ii, U), p(b[4], D), p(s.use, U), D(tl), C.c_longlong(cap), single, Z, p(os_, I), p(oi, I), p(ov, D), p(rh, D), p(rw, I), p(st, D))
    return [(oi[os_[t]:os_[t + 1]].copy(), ov[os_[t]:os_[t + 1]].copy(), float(rh[t]), int(rw[t])) for t in range(k)], st.copy()
def run(arg):
    root, so, tl, name, arm = arg; r = dict(p=name, st=arm)
    try:
        opt = solu().get(name); s = Inst(root, name); lib = C.CDLL(so); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 100.0); h.readModel(s.pre + "_lp.mps"); off = s.h.getLp().offset_; t0 = time.time(); h.run(); r["lpt"] = round(time.time() - t0, 2)
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: return dict(r, err="LP " + str(h.getModelStatus()))
        ref = np.loadtxt(s.pre + "_ref.txt", ndmin=1) if os.path.exists(s.pre + "_ref.txt") else None; z = z0 = h.getInfo().objective_function_value + off; t0 = time.time(); nc = rounds = bad = 0; sept = 0; first = None; seen = set(); conv = False; h.setOptionValue("time_limit", 1e9)
        if opt is not None and opt < z0 - 1e-6 * max(1, abs(opt)) and -opt > z0 - 1e-6 * max(1, abs(opt)): opt = -opt
        while time.time() - t0 < tl:
            x = np.clip(np.array(h.getSolution().col_value), s.lb, s.ub); L, st = sep(lib, s, x, 1 if arm == "s1" else 0, max(1.0, tl - (time.time() - t0)) / (1 if rounds else 2)); sept += st[0]; add = 0
            if first is None: first = dict(cuts=len(L), t=round(st[0], 3), probes=int(st[1]), rows=int(st[2]), dead=int(st[4]), rk=dict(zip(*[q.tolist() for q in np.unique([s.kind[q[3]] for q in L], return_counts=True)])) if L else {})
            for c, v, u, i in L:
                key = (i, tuple(np.sort(c).tolist()))
                if key in seen: continue
                seen.add(key)
                if ref is not None and float(v @ ref[c]) > u + 1e-5 * max(1, abs(u), np.abs(v).max()): bad += 1; r.setdefault("badex", [i, float(v @ ref[c]) - u]); continue
                h.addRow(-INF, u, len(c), c, v); add += 1
            if not add: conv = st[0] < tl * .4; break
            h.setOptionValue("time_limit", h.getRunTime() + max(2.0, tl)); h.run(); nc += add; rounds += 1
            if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: r["end"] = str(h.getModelStatus()); break
            z = h.getInfo().objective_function_value + off
        g = None if opt is None or abs(opt - z0) < 1e-6 * max(1, abs(opt)) else round((z - z0) / (opt - z0), 4)
        return dict(r, z0=z0, z=z, opt=opt, closed=g, cuts=nc, rounds=rounds, ref=ref is not None, bad=bad, conv=conv, sept=round(sept, 2), t=round(time.time() - t0, 1), first=first)
    except Exception as e: return dict(r, err=repr(e)[:200])
if __name__ == "__main__":
    root, so, of, tl, arms = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5].split(","); done = {(q["p"], q["st"]) for q in map(json.loads, open(of))} if os.path.exists(of) else set()
    with mp.Pool(int(os.environ.get("PAR", 4)), maxtasksperchild=1) as P, open(of, "a") as f:
        for r in P.imap_unordered(run, [(root, so, tl, p, t) for p in sys.argv[6:] for t in arms if (p, t) not in done]): f.write(json.dumps(r, ensure_ascii=False, default=lambda v: v.item()) + "\n"); f.flush()
