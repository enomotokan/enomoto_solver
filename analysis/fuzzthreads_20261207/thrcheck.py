import sys, runpy, collections
import enomoto_solver.model as m
seen = collections.Counter(); orig = m.Model.solve
def solve(self, *a, **k):
    seen[k.get("threads", a[5] if len(a) > 5 else None)] += 1
    return orig(self, *a, **k)
m.Model.solve = solve
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    print("THREADS-SEEN", dict(seen), file=sys.stderr)
