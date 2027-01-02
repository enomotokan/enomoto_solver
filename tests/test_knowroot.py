"""1 スレッドの根の LP の合間の LCG が、木の断った自分の解に頼って閉じても、誤答にならないこと (ENOMOTO_MIP_KNOWROOT、
analysis/knowclose_20270102 の 5.1 節)。ENOMOTO_MIP_KNOWTEST=q で木に解を断らせる。確かめを切ると悪い値を最適と返す 3 問
(analysis/prelcg_20261206/fuzz_rcbig.py の seed 320・2016・3931、最適値は HiGHS 1.16.1)。"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data" / "knowroot.json"
SOLVE = """
import json, sys
from enomoto_solver import Model
q = json.load(open(sys.argv[1]))[int(sys.argv[2])]
m = Model(); x = [m.add_variable(int, 0, float("inf") if u is None else u) for u in q["up"]]
m.set_objective(sum(c * v for c, v in zip(q["cost"], x)))
for r, l, u in zip(q["rows"], q["rlo"], q["rup"]):
    e = sum(a * x[j] for j, a in r)
    if l == u:
        m.add_constraint(e == l)
    else:
        if l is not None: m.add_constraint(e >= l)
        if u is not None: m.add_constraint(e <= u)
s = m.solve(mip_rel_gap=1e-9, threads=1)
print("RESULT", s.status, s.objective)
"""


def solve(i, **env):
    base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    r = subprocess.run([sys.executable, "-c", SOLVE, str(DATA), str(i)], env=dict(base, **env), capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    _, st, z = next(l for l in r.stdout.splitlines() if l.startswith("RESULT")).split()
    return st, float(z)


@pytest.mark.parametrize("i", range(3))
def test_rejected_lcg_solution_does_not_close_the_tree(i):
    opt = json.loads(DATA.read_text())[i]["opt"]
    for env in ({}, {"ENOMOTO_MIP_KNOWTEST": "q"}):
        st, z = solve(i, **env)
        assert st == "optimal" and abs(z - opt) <= 1e-6 * (1 + opt), (env, st, z, opt)
