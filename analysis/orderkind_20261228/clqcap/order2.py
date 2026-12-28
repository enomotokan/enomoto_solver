"""order.py と同じ模しを、上限に着く問題の ×1・q5・q6 で、番号の順 (今) と元の行の長い順だけで行う。python3 order2.py <名前...> (前処理の書き出しは作業用の置き場 $W)"""
import os, subprocess, sys
W = os.environ["W"]; C = "/home/user/enomoto_solver/.miplib_cache"
def pre(name, mps, cap):
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH="/home/user/es_fix_so/tip", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED=f"{W}/{name}_a.mps", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=f"{W}/{name}_b{cap}.mps", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3="/dev/null", ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1", ENOMOTO_MIP_CLQEXT_CAP=cap)
    return subprocess.run([sys.executable, "/home/user/es_fix/scripts/run_miplib_benchmark.py", "--worker-ours", mps, "--time-limit", "200", "--threads", "1"], env=e, capture_output=True, text=True, errors="replace").stderr
src = open(os.path.dirname(os.path.abspath(__file__)) + "/order.py").read().split("O = {")[0]
for p in sys.argv[1:]:
    for q in ("", "__q5", "__q6"):
        m = f"{C}/{p}{q}.mps"
        if not os.path.exists(m):
            m = f"{W}/{p}{q}.mps"
            if not os.path.exists(m): subprocess.run([sys.executable, "-I", "/home/user/enomoto_solver/analysis/frac_20261226/permute_mps.py", f"{C}/{p}.mps", m, q[3:]], check=True)
        pre(p + q, m, "0")
        try:
            g = {}; sys.argv = ["x", f"{W}/{p}{q}_a.mps", f"{W}/{p}{q}_b0.mps"]
            print(p + q, end=" ", flush=True); exec(src + '\nfor k, o in {"番号の順 (今)": ext, "長い順": sorted(ext, key=lambda i: -len(RA[i]))}.items():\n    r = take(o); print("  ", k, "延長", len(r), "足した", sum(add[i] for i in r), "LP", round(solve(r)[0], 4), flush=True)', g)
        except Exception as x: print("できない", repr(x)[:200], flush=True)
        for f in ("_a.mps", "_a.mps_0.mps", "_b0.mps"):
            if os.path.exists(f"{W}/{p}{q}{f}"): os.truncate(f"{W}/{p}{q}{f}", 0)
