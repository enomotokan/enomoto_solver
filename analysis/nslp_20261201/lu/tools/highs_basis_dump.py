"""HiGHS (前処理なし・双対単体法・1 スレッド) を反復の上限つきで回し、そのときの基底を lu_dump.bin の形 (行ごと) で書き出す。
python highs_basis_dump.py 問題.mps 出力.bin 上限1,上限2,...  (上限ごとに初めから解き直す)"""
import sys, os, tempfile, time, struct
import numpy as np, highspy
src, out, limits = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(",")]
fd, lp = tempfile.mkstemp(suffix=".mps", dir=os.path.dirname(os.path.abspath(out))); os.close(fd)
with open(src) as f, open(lp, "w") as g:
    for l in f:
        if "MARKER" not in l: g.write(l)
fo = open(out, "wb")
for lim in limits:
    h = highspy.Highs()
    for k, v in [("presolve", "off"), ("solver", "simplex"), ("simplex_strategy", 1), ("threads", 1), ("output_flag", False), ("simplex_iteration_limit", lim)]:
        h.setOptionValue(k, v)
    h.readModel(lp)
    t0 = time.perf_counter(); h.run(); t = time.perf_counter() - t0
    it = int(h.getInfo().simplex_iteration_count)
    b = h.getBasis(); L = h.getLp(); A = L.a_matrix_
    start = np.array(A.start_); index = np.array(A.index_); value = np.array(A.value_)
    m, n = L.num_row_, L.num_col_
    cs = [int(s == highspy.HighsBasisStatus.kBasic) for s in b.col_status]
    rs = [int(s == highspy.HighsBasisStatus.kBasic) for s in b.row_status]
    rows = [[] for _ in range(m)]
    slot = 0; nstruct = 0
    for j in range(n):
        if cs[j]:
            for p in range(start[j], start[j + 1]):
                rows[index[p]].append((slot, value[p]))
            slot += 1; nstruct += 1
    for i in range(m):
        if rs[i]:
            rows[i].append((slot, 1.0)); slot += 1
    assert slot == m, (slot, m)
    nnz = sum(len(r) for r in rows)
    buf = bytearray(struct.pack("<Q", m))
    for r in rows:
        r.sort()
        buf += struct.pack("<Q", len(r))
        for (j, v) in r:
            buf += struct.pack("<Qd", j, v)
    fo.write(buf); fo.flush()
    print(f"limit={lim} iters={it} time={t:.1f}s status={h.getModelStatus()} basic_struct={nstruct} nnz(B)={nnz}", flush=True)
os.unlink(lp)
