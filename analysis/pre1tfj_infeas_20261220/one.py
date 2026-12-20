import sys, os, time
sys.argv = ['x', '0']
src = open('scripts/mip_fuzz_sym_infeas.py').read().split('# HiGHS と')[0]
exec(src)
from enomoto_solver import Model
seed, th = int(os.environ['SEED']), int(os.environ['TH'])
lo, up, c, it, rows, rlo, rup = gen(seed)
M = Model(); xs = [M.add_variable(int, lo[j], up[j]) for j in range(len(lo))]
M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
for r, l, u in zip(rows, rlo, rup):
    e = sum(v * xs[j] for j, v in r)
    if l == u: M.add_constraint(e == l)
    else:
        if l > -inf: M.add_constraint(e >= l)
        if u < inf: M.add_constraint(e <= u)
t = time.time(); s = M.solve(mip_rel_gap=1e-9, threads=th, log=True); print("WALL", s.status, time.time() - t, file=sys.stderr)
