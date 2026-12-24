"""fuzz の台本を、時間の制限を付けて回す (`ENOMOTO_MIP_CUTPROG` は制限時間が有限のときだけ働くため)。python3 fuzz_tl.py <台本> [引数...]"""
import runpy, sys
import enomoto_solver.model as m
orig = m.Model.solve
def solve(self, *a, **k):
    if len(a) == 0 and k.get("time_limit") is None: k["time_limit"] = 600.0
    return orig(self, *a, **k)
m.Model.solve = solve
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
