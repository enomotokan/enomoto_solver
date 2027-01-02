"""計数器の書き出した変更を当てた根の LP の値: python3 lp.py <前処理後.mps> <変更> <LP の秒> → 1 行の JSON。
腕: V = 列の消去 (x = v0 + (v1 − v0) y、B は固定)、L = IBAGG の今の組、M = L に緩めた組も足す (破る行だけ繰り返し足す)、C = 費用のある列の締め。"""
import json, sys, time
import highspy, numpy as np
f, g, T = sys.argv[1], sys.argv[2], float(sys.argv[3]); INF = highspy.kHighsInf
D = {k: [] for k in "VBLMC"}
for l in open(g):
    t = l.split()
    if t[0] in "RLM": D["V" if t[0] == "R" else t[0]].append([float(x) for x in t[1:]])
    else: D[t[0]].append([float(x) for x in t[1:]])
D = {k: np.array(v, float) for k, v in D.items()}
def new():
    h = highspy.Highs(); h.silent(); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", T); h.readModel(f); n = h.getNumCol()
    h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kContinuous] * n)); h.setOptionValue("solver", "simplex"); return h
def val(h):
    h.run(); return h.getInfo().objective_function_value if h.getModelStatus() == highspy.HighsModelStatus.kOptimal else ("INF" if h.getModelStatus() == highspy.HighsModelStatus.kInfeasible else None)
def add(h, a): h.addRows(len(a), a[:, 0], a[:, 1], 2 * len(a), np.arange(0, 2 * len(a), 2, dtype=np.int32), a[:, [2, 4]].astype(np.int32).ravel(), a[:, [3, 5]].ravel())
def links(h, arr):
    v, k, t0 = val(h), 0, time.time()
    for _ in range(60):
        if not isinstance(v, float) or time.time() - t0 > T or not len(arr): break
        x = np.array(h.getSolution().col_value); s = x[arr[:, 2].astype(int)] * arr[:, 3] + x[arr[:, 4].astype(int)] * arr[:, 5]; w = np.maximum(arr[:, 0] - s, s - arr[:, 1]) / np.hypot(1, arr[:, 5]); q = np.where(w > 1e-5)[0]
        if not len(q): break
        q = q[np.argsort(-w[q])[:20000]]; add(h, arr[q]); k += len(q); u = val(h)
        if not isinstance(u, float): v = u; break
        v = u
    return v, k
t0 = time.time(); h = new(); o = dict(p=f.split("/")[-1][:-4], lp=val(h), nV=len(D["V"]), nB=len(D["B"]), nL=len(D["L"]), nM=len(D["M"]), nC=len(D["C"])); o["lp_s"] = round(time.time() - t0, 2)
if isinstance(o["lp"], float):
    if len(D["V"]) or len(D["B"]):
        h = new(); 
        if len(D["V"]): add(h, D["V"])
        for j, a, b in (D["B"] if len(D["B"]) else []): h.changeColBounds(int(j), a, b)
        o["V"] = val(h)
    if len(D["L"]) or len(D["M"]):
        h = new(); o["L"], o["kL"] = links(h, D["L"])
        if len(D["M"]): o["M"], o["kM"] = links(h, np.vstack([x for x in (D["L"], D["M"]) if len(x)]))
    if len(D["C"]):
        h = new()
        for j, a, b in D["C"]: h.changeColBounds(int(j), a if np.isfinite(a) else -INF, b if np.isfinite(b) else INF)
        o["C"] = val(h)
o["sec"] = round(time.time() - t0, 1); print(json.dumps(o))
