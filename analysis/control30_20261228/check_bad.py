"""fuzz_switch.py --wide の種で、正しい値 (選び方の全列挙)・既定の ENOMOTO・HiGHS (既定と厳しい許容) を並べ、最良の選び方を元の行に代入して破れを確かめる: python3 check_bad.py 種..."""
import sys; S = [int(a) for a in sys.argv[1:]]; sys.argv = ["x", "1", "--wide"]
import itertools, highspy, fuzz_switch as f
from enomoto_solver import Model
sys.path.insert(0, "../../scripts"); import mip_fuzz_bigm as bm  # noqa: E402
for sd in S:
    q = f.gen(sd); print("seed", sd, "form", q[3], "M", q[4], "truth", f.truth(q)[0]); C = []; R = []; ob = []; a0, c0, o0 = Model.add_variable, Model.add_constraint, Model.set_objective
    # 問題の行と列は、選び方を固定した問題を同じ組み立てで解いて確かめる (0-1 列の境界だけ変える)
    for gap in (1e-9, 1e-4):
        for t in (1, 4):
            import os; os.environ["ENOMOTO_MIP_THREADS"] = str(t); so = Model.solve; Model.solve = lambda self, **k: so(self, **{**k, "mip_rel_gap": gap}); print("  ENOMOTO", t, "T gap", gap, *f.ours(q)); Model.solve = so
    best = None
    for s in itertools.product(range(q[1]), repeat=q[2]):
        n = [0]
        def av(self, ty, lo, up):
            if ty is int: i = n[0]; n[0] += 1; v = float(s[i // q[1]] == i % q[1]); return a0(self, float, v, v)
            return a0(self, ty, lo, up)
        Model.add_variable = av; r = f.ours(q); Model.add_variable = a0
        if r[0] == "optimal" and (best is None or r[1] < best[0]): best = (r[1], s)
    print("  選び方を固定した LP (大 M の行つき) の最良", best)
