"""2 つの版の最大 RSS (交互)。python3 rsspair.py <前,後> <回数> <スレッド> <秒> <問題,…>"""
import json, os, statistics as st, subprocess, sys
from pathlib import Path
WT = Path(__file__).resolve().parents[2]; ARMS, N, T, TL = sys.argv[1].split(","), int(sys.argv[2]), sys.argv[3], sys.argv[4]
for p in sys.argv[5].split(","):
    g = {a: [] for a in ARMS}
    for i in range(N):
        for a in ARMS[:: 1 if i % 2 == 0 else -1]:
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=f"/home/user/es_ab/{a}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1")
            o = subprocess.run([sys.executable, "-c", "import resource,subprocess,sys;subprocess.run(sys.argv[1:],capture_output=True);print(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss//1024)", sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / f".miplib_cache/{p}.mps"), "--time-limit", TL, "--threads", T], env=env, capture_output=True, text=True, cwd="/").stdout
            g[a].append(int(o))
    print(p, T + "T", {a: (st.median(v), v) for a, v in g.items()}, flush=True)
