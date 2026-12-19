"""問題ごとの目的の形 (項の数・重みの種類・0-1 の項の割合) を出す → objstat.json。2 節で core の効く問題の形を見るのに使う。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb
from ortools.linear_solver.python import model_builder as mb
out = {}
for p in (D / "probs.txt").read_text().split():
    m = mb.Model()
    m.import_from_mps_file(str(rb.fetch(p, WT / ".miplib_cache")))
    df = m.get_variables()
    c = df["objective_coefficient"] if "objective_coefficient" in df else None
    nz = [(abs(float(v.objective_coefficient)), v.lower_bound, v.upper_bound) for v in m.get_variables() if v.objective_coefficient != 0] if c is None else None
    if nz is None:
        sub = df[df["objective_coefficient"] != 0]
        nz = list(zip(sub["objective_coefficient"].abs(), sub["lower_bound"], sub["upper_bound"]))
    nb = sum(1 for _, lb, ub in nz if lb == 0 and ub == 1)
    w = sorted(set(round(x, 9) for x, _, _ in nz))
    out[p] = {"nobj": len(nz), "nvar": m.num_variables, "nbinobj": nb, "nw": len(w), "wmax_wmin": (w[-1] / w[0]) if w else 0}
    print(p, out[p], flush=True)
(D / "objstat.json").write_text(json.dumps(out, indent=0))
