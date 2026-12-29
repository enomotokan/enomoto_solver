"""2 本で残った組を 1 本の形に戻した LP と、そのままの LP を比べる: python oneform.py 前処理後の MPS ... (値・秒・反復。3 回の最小の秒)"""
from rc import *
def run(h, P):
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("time_limit", 60.0); g.setOptionValue("threads", 1); q = h.getLp(); q.integrality_ = []; g.passModel(q)
    if P:
        for i, k, c, v, L, U in P: g.addRow(L, U, len(c), np.array(c, dtype=np.int32), v)
        d = np.array(sorted(x for p in P for x in p[:2]), dtype=np.int32); g.deleteRows(len(d), d)
    t = []
    for _ in range(3): g.clearSolver(); t0 = g.getRunTime(); g.run(); t.append(g.getRunTime() - t0)
    return g.getInfo().objective_function_value, min(t), g.getInfo().simplex_iteration_count, g.getNumRow()
for f in sys.argv[1:]:
    h = load(f); P = pairs(arrays(h)); A, B = run(h, None), run(h, P); print(os.path.basename(f)[:-4], f"組 {len(P)} | 2 本 {A[0]:.9g} {A[1]:.3f} 秒 {A[2]} 反復 {A[3]} 行 | 1 本 {B[0]:.9g} {B[1]:.3f} 秒 {B[2]} 反復 {B[3]} 行")
