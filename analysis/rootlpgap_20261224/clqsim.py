"""sorrell3 (辺だけの詰め込み行) のクリークの被覆の模型。行 (辺) を番号順に見て、まだどのクリークにも含まれない辺だけを拡張する。
足す文字の選び方: idx = 番号順、rnd = 乱択の順、new = まだ覆っていない辺が一番多く増える文字 (同点は番号順)。
最後に、ほかに含まれるクリークはできない (拡張は極大) ので、行の数・非零と LP の値を出す。python3 clqsim.py 選び方 [種]"""
import json, random, sys, time
from pathlib import Path
import highspy, numpy as np
W, S = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
assert h.readModel(str(Path(__file__).resolve().parents[2] / ".miplib_cache/sorrell3.mps")) == highspy.HighsStatus.kOk
lp = h.getLp(); n = lp.num_col_; h.ensureRowwise() if hasattr(h, "ensureRowwise") else None
M = lp.a_matrix_; st, ix = np.array(M.start_), np.array(M.index_)
if M.format_ == highspy.MatrixFormat.kColwise:
    r = [[] for _ in range(lp.num_row_)]
    for j in range(n):
        for k in range(st[j], st[j + 1]): r[ix[k]].append(j)
else: r = [list(ix[st[i]:st[i + 1]]) for i in range(lp.num_row_)]
assert all(len(e) == 2 for e in r)
A = np.zeros((n, n), bool)
for a, b in r: A[a, b] = A[b, a] = True
cov = np.zeros((n, n), bool); rng = random.Random(S); C = []; t0 = time.time()
for a, b in r:
    if cov[a, b]: continue
    c = [a, b]; cand = A[a] & A[b]
    while True:
        v = np.flatnonzero(cand)
        if not len(v): break
        if W == "idx": x = v[0]
        elif W == "rnd": x = v[rng.randrange(len(v))]
        else: x = v[np.argmax((~cov[np.ix_(v, c)]).sum(1))]
        c.append(int(x)); cand &= A[x]
    cov[np.ix_(c, c)] = True; C.append(c)
t = time.time() - t0; nz = sum(map(len, C))
g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); g.setOptionValue("time_limit", 200.0)
c = np.array(lp.col_cost_)
g.addVars(n, np.zeros(n), np.ones(n)); g.changeColsCost(n, np.arange(n, dtype=np.int32), c)
g.addRows(len(C), np.full(len(C), -1e30), np.ones(len(C)), nz, np.cumsum([0] + [len(x) for x in C[:-1]]).astype(np.int32), np.concatenate(C).astype(np.int32), np.ones(nz))
t1 = time.time(); g.run()
print(json.dumps({"how": W, "seed": S, "cliques": len(C), "nnz": nz, "secs": round(t, 1), "status": g.modelStatusToString(g.getModelStatus()), "lp": g.getInfo().objective_function_value, "lpsec": round(time.time() - t1, 1)}), flush=True)
