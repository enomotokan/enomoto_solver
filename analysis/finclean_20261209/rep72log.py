"""rep72.py と同じく種 72 (rc) を何回も解き、誤答 (390 以外) の回の標準エラー (ENOMOTO_MIP_LOG=1) を logs/r72_<k>.log に残す: python rep72log.py 回数 [残す数]"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts"))
_argv = sys.argv; sys.argv = [_argv[0], "0"]
import mip_fuzz_bigbound as fb  # noqa: E402
sys.argv = _argv
from enomoto_solver import Model  # noqa: E402
K = int(sys.argv[1]); keep = int(sys.argv[2]) if len(sys.argv) > 2 else 3
lp, upb = fb.gen(72, "rc")
L = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
saved = os.dup(2); got = 0
for k in range(K):
    tf = tempfile.TemporaryFile(mode="w+b")
    os.dup2(tf.fileno(), 2)
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], upb[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -float("inf"): M.add_constraint(e >= l)
            if u < float("inf"): M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=4, log=True)
    os.dup2(saved, 2)
    if s.objective != 390.0:
        got += 1
        tf.seek(0)
        open(os.path.join(L, f"r72_{k}.log"), "wb").write(tf.read())
        print("run", k, s.status, s.objective, [x.value for x in xs], flush=True)
        if got >= keep:
            break
    tf.close()
print("done", k + 1, "bad", got)
