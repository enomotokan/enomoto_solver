"""種の、HiGHS の解・当方の研磨なしの解・当方の既定の解の目的値と元の問題での最大違反 (絶対・行の尺度で割った相対・その行) を出す: PYTHONPATH=/root/hs116 python viol2.py 種"""
import os, sys, subprocess, json
s = int(sys.argv[1]); sys.argv = ['x', '0']
import fuzz_smallcoef as F, highspy
lp = F.gen(s); lo, up, c, it, rows, rlo, rup = lp
def viol(x):
    worst = (0.0, 0.0, None)
    for j in range(len(x)):
        for d in (lo[j] - x[j], x[j] - up[j]):
            if d > worst[0]: worst = (d, d / (1 + abs(up[j])), f"bound x{j}")
        if it[j] and abs(x[j] - round(x[j])) > worst[0]: worst = (abs(x[j] - round(x[j])), abs(x[j] - round(x[j])), f"int x{j}")
    for i, (r, l, u) in enumerate(zip(rows, rlo, rup)):
        a = sum(q * x[j] for j, q in r); sc = max(abs(l) if l > -F.inf else 0, abs(u) if u < F.inf else 0, sum(abs(q * x[j]) for j, q in r))
        for d in ((l - a) if l > -F.inf else 0, (a - u) if u < F.inf else 0):
            if d > worst[0]: worst = (d, d / sc, f"row {i}")
    return worst
obj = lambda x: sum(cc * v for cc, v in zip(c, x))
h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 1e-9); K = highspy.kHighsInf
for j in range(len(lo)):
    h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
    if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
for r, l, u in zip(rows, rlo, rup): h.addRow(l if l > -F.inf else -K, u if u < F.inf else K, len(r), [a for a, _ in r], [b for _, b in r])
h.run(); xh = list(h.getSolution().col_value)
print(f"HiGHS 1.16.1: obj {obj(xh)!r} viol abs {viol(xh)[0]:.3e} rel {viol(xh)[1]:.3e} at {viol(xh)[2]} ints {[round(v) for v, t in zip(xh, it) if t]}")
code = "import sys,json;sys.argv=['x','0'];import fuzz_smallcoef as F;print('J'+json.dumps(F.ours(F.gen(%d))[2]))" % s
for name, extra in (("ours no polish", {"ENOMOTO_MIP_NO_POLISH": "1"}), ("ours default", {})):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(extra); e["ENOMOTO_MIP_THREADS"] = "1"; e["ENOMOTO_MIP_REL_GAP"] = "1e-9"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=e).stdout
    x = json.loads([l for l in out.splitlines() if l.startswith("J")][-1][1:])
    v = viol(x)
    print(f"{name}: obj {obj(x)!r} viol abs {v[0]:.3e} rel {v[1]:.3e} at {v[2]} ints {[round(q) for q, t in zip(x, it) if t]}")
