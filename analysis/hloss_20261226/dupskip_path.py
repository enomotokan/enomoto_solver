"""選抜の同じカットの飛ばし (CUTSEL_DUPSKIP) の切・入で、ノード数・目的値・下界とラウンドごとのカットの本数・LP の値が同じかを見る。使い方: dupskip_path.py <版の木> <問題...>"""
import subprocess, json, os, sys, re
W = sys.argv[1]
for p in sys.argv[2:]:
    R = []
    for v in "01":
        e = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
        e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_CUTSEL_DUPSKIP=v, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT="200")
        r = subprocess.run(["python3", W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/enomoto_solver/.miplib_cache/{p}.mps", "--time-limit", "300", "--threads", "1"], env=e, cwd="/", capture_output=True, text=True)
        j = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
        rd = [re.sub(r"sep [0-9.]+s, |\([0-9.]+s\)", "", l) for l in r.stderr.splitlines() if re.match(r"MIP: cut round \d+: \d+ cuts", l)]
        R.append(((j["nodes"], j["objective"], j["bound"], j["status"]), rd))
    print(p, "同じ" if R[0] == R[1] else "違う", R[1][0], "ラウンド", len(R[1][1]), flush=True)
