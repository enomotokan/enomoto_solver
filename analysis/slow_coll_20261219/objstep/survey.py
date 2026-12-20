# P58 で DUALFREE・DUAL_TIGHT が何本の行を上げ、目的の刻みと前処理の大きさがどう変わるかを数える (1T・5 秒で打ち切り)
import os, re, subprocess, sys, json
sys.path.insert(0, "/home/user/es_slow/analysis/cbcimpl_20261029"); import probs
W = "/home/user/es_slow"
ARMS = {"D": {}, "DF": {"ENOMOTO_AGG_DUALFREE_INEQ": "1"}, "DT": {"ENOMOTO_MIP_DUAL_TIGHT_INEQ": "1"}}
for p in probs.PROBS:
    row = {"p": p}
    for a, ex in ARMS.items():
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ex, ENOMOTO_MIP_LOG="1", ENOMOTO_DEBUG_AGGREGATOR="1", ENOMOTO_MIP_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python")
        try:
            r = subprocess.run([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{W}/.miplib_cache/{p}.mps", "--time-limit", "5", "--threads", "1"], env=env, cwd="/", capture_output=True, text=True, timeout=120)
            e = r.stderr
        except subprocess.TimeoutExpired as x:
            e = (x.stderr or b"").decode() if isinstance(x.stderr, bytes) else (x.stderr or "")
        prom = sum(int(m) for m in re.findall(r"(?:DUALFREE_INEQ|dual tight inequalities): round=\d+ promoted=(\d+)", e))
        st = re.findall(r"objective step with implied integers: (\S+)", e)
        sz = re.findall(r"root LP size: rows (\d+), free columns (\d+)", e)
        row[a] = {"prom": prom, "step": st[0] if st else None, "size": sz[0] if sz else None}
    print(json.dumps(row), flush=True)
