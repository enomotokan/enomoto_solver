"""試作 ENOMOTO_MIP_CLQEXT_ORDER=l の、実際の前処理でのクリークの延長の後の LP の値。腕: 今 (番号の順)・l (長い順)・full (上限なし)。python3 real.py <名前...>"""
import os, re, subprocess, sys, highspy
W = os.environ["W"]; C = "/home/user/enomoto_solver/.miplib_cache"
A = {"今": {}, "l": {"ENOMOTO_MIP_CLQEXT_ORDER": "l"}, "full": {"ENOMOTO_MIP_CLQEXT_CAP": "0"}}
def lp(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 300.0); h.readModel(f); h.setOptionValue("solve_relaxation", True); h.run()
    return f"{h.getInfo().objective_function_value:.4f}" if h.modelStatusToString(h.getModelStatus()) == "Optimal" else h.modelStatusToString(h.getModelStatus())
for p in sys.argv[1:]:
    for q in ("", "__q5", "__q6", "__q7", "__q8"):
        m = f"{C}/{p}{q}.mps"
        if not os.path.exists(m):
            m = f"{W}/{p}{q}.mps"
            if not os.path.exists(m): subprocess.run([sys.executable, "-I", "/home/user/enomoto_solver/analysis/frac_20261226/permute_mps.py", f"{C}/{p}.mps", m, q[3:]], check=True)
        o = []
        for a, x in A.items():
            f = f"{W}/real_{a}.mps"; e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH="/home/user/es_fix_so/clqo", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=f, ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3="/dev/null", ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1", **x)
            if os.path.exists(f): os.truncate(f, 0)
            err = subprocess.run([sys.executable, "/home/user/es_fix/scripts/run_miplib_benchmark.py", "--worker-ours", m, "--time-limit", "200", "--threads", "1"], env=e, capture_output=True, text=True, errors="replace").stderr
            n = re.findall(r"clique extension: (\d+) rows extended, (\d+) nonzeros", err); o.append(f"{a} {lp(f)} ({n[-1][0] if n else '-'} 行)")
        print(p + q, "|", " | ".join(o), flush=True)
