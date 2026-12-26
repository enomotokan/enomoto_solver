"""前処理の最後の問題で、1 列のプロービングを不動点まで巡回: 打ち切り値なし・前処理が知っていた解の値・一番良い値。python3 cutprobe.py 置き場所 vi.so 問題 知っていた値 一番良い値 → cutprobe.jsonl"""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); D, SO, P, U1, U2 = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]); os.environ["VI_ROOT"] = "1"; os.environ["VI_NOCUT"] = "1"; sys.argv = ["vi.py", D, SO, "0"]
src = open(HERE + "/vi.py").read().replace('    ok, L, U, out = run(l0, u0, none, 0);', '    ok, L, U, out = run(l0, u0, none, 0);', 1).replace("    INT = I == 1; B0", '    globals()["GOT"] = (I, E, IB, ss, cl, vl, rhs, l0, u0, c, lp, n); return {}\n    INT = I == 1; B0', 1).replace('"time_limit", 60.0)', '"time_limit", 0.1)', 1)
G = {"__file__": HERE + "/vi.py", "__name__": "x"}; exec(compile(src, "vi.py", "exec"), G); G["one"](P)
import highspy, numpy as np
I, E, IB, ss, cl, vl, rhs, l0, u0, c, lp, n = G["GOT"]; lib = G["lib"]; B = (I == 1) & (l0 == 0) & (u0 == 1); lp.integrality_ = []; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.passModel(lp); idx = np.arange(n, dtype=np.int32)
def val(l, u): h.changeColsBounds(n, idx, np.where(l <= -1e20, -highspy.kHighsInf, l), np.where(u >= 1e20, highspy.kHighsInf, u)); h.run(); return h.getInfo().objective_function_value if h.getModelStatus() == highspy.HighsModelStatus.kOptimal else None
def run(l, u, seed): l, u = l.copy(), u.copy(); o = np.zeros(4, np.int64); return bool(lib.run(l, u, len(seed), np.array(seed, np.int32), 0, 4 * 10**8, o)), l, u, int(o[0])
for nm, z in (("なし", 1e20), ("前処理の解", U1), ("最良", U2)):
    if z < 1e20: z += 1e-6 * max(1, abs(z))
    rhs[-1] = z; lib.init(n, len(rhs), np.array(ss, np.int32), np.concatenate(cl).astype(np.int32), np.concatenate(vl).astype(float), np.array(rhs, float), I, len(E), np.ascontiguousarray(np.array(E, np.int32).reshape(-1, 2)), len(IB), np.ascontiguousarray(np.array([q[:3] for q in IB], np.int32).reshape(-1, 3)), np.array([q[3] for q in IB], float), l0, u0)
    ok, l, u, T = run(l0, u0, np.zeros(0, int)); t = time.time(); H = [dict(fix=int((B & (l == u)).sum()), work=T, lp=val(l, u))]; bad = not ok
    while not bad and time.time() - t < 400 and len(H) < 30:
        k0 = (l.copy(), u.copy())
        for q in np.flatnonzero(B & (l < u)):
            if l[q] == u[q]: continue
            r = []
            for v in (0.0, 1.0): x, y = l.copy(), u.copy(); x[q] = y[q] = v; g, x, y, w = run(x, y, [q]); T += w; r.append((x, y) if g else None)
            if not r[0] and not r[1]: bad = True; break
            x, y = (np.minimum(r[0][0], r[1][0]), np.maximum(r[0][1], r[1][1])) if r[0] and r[1] else (r[0] or r[1]); ch = np.flatnonzero((x > l + 1e-6) | (y < u - 1e-6))
            if len(ch): g, l, u, w = run(np.maximum(l, x), np.minimum(u, y), ch); T += w; bad |= not g
            if bad: break
        H.append(dict(fix=int((B & (l == u)).sum()), work=T, lp=None if bad else val(l, u)))
        if np.array_equal(k0[0], l) and np.array_equal(k0[1], u): break
    d = dict(p=P, cut=nm, z=z, free=int(B.sum()), infeasible=bad, rounds=H, secs=round(time.time() - t, 1)); open(HERE + "/cutprobe.jsonl", "a").write(json.dumps(d) + "\n"); print(json.dumps(d, ensure_ascii=False), flush=True)
