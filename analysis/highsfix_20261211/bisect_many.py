"""種ごとに、切り替えを 1 つずつ入れて当方の値が比べ先の値 (ref) に届くかを見る: python bisect_many.py 種:ref ..."""
import os, subprocess, sys, re
from concurrent.futures import ThreadPoolExecutor
TOG = ["ENOMOTO_MIP_NO_PRESOLVE=1", "ENOMOTO_MIP_NO_CUTS=1", "ENOMOTO_MIP_NO_PROBING=1", "ENOMOTO_MIP_NO_LP_PROBE=1", "ENOMOTO_MIP_NO_CONFLICTS=1",
       "ENOMOTO_MIP_NO_POLISH=1", "ENOMOTO_MIP_POLISH_STRICT=0", "ENOMOTO_MIP_NO_RESTART=1", "ENOMOTO_MIP_NO_SYMMETRY=1", "ENOMOTO_MIP_NO_COEF_TIGHTEN=1",
       "ENOMOTO_MIP_NO_PATH_AGG=1", "ENOMOTO_MIP_FORCEQ_INT=0", "ENOMOTO_MIP_DUALEQ=0", "ENOMOTO_MIP_DOMCOL=0", "ENOMOTO_MIP_NO_TINY_WIDTH_FIX=1",
       "ENOMOTO_MIP_NO_IMPLINT=1", "ENOMOTO_DBG_SKIP=eqprop", "ENOMOTO_DBG_SKIP=doubleton", "ENOMOTO_DBG_SKIP=dualfix", "ENOMOTO_MIP_NO_EARLY_REDCOST=1", "ENOMOTO_MIP_NO_DUAL_PROOF=1"]
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_REL_GAP="1e-9")
def val(s, t):
    e = dict(env0)
    if t: k, v = t.split("="); e[k] = v
    r = subprocess.run([sys.executable, "one.py", str(s)], capture_output=True, text=True, env=e, timeout=600)
    m = re.search(r"RESULT \('(\w+)', ([^)]*)\)", r.stdout + r.stderr)
    return (m.group(1), float(m.group(2)) if m and m.group(2) != "None" else None) if m else ("err", None)
def one(arg):
    s, ref = arg.split(":"); ref = float(ref)
    ok = lambda v: v[1] is not None and abs(v[1] - ref) <= 1e-6 * (1 + abs(ref))
    d = val(s, None)
    fixes = [t for t in TOG if ok(val(s, t))]
    return f"{s} ref {ref} default {d} fixed-by {fixes}"
with ThreadPoolExecutor(3) as ex:
    for line in ex.map(one, sys.argv[1:]):
        print(line, flush=True)
