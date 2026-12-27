"""240 問の前処理だけを通し、プロービングの順の影響を数える: python3 ordcount.py <scratch> <版の置き場> <並列>。結果は ord.jsonl。
h = HiGHS の既定、hl = HiGHS の順だけ当方と同じ (非零の多い順、HIGHS_PRBORD=len)、o = 当方 (最初の求解の前処理の PRELCG P の行)"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; S, V, W = sys.argv[1:4]; O = D / "ord.jsonl"
P = json.load(open(M / "analysis/rel240f_20261223/problems.json"))["all"]
done = {(r["p"], r["a"]) for r in map(json.loads, open(O))} if O.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith(("ENOMOTO_", "HIGHS_"))} | {"OPENBLAS_NUM_THREADS": "1"}
def run(j):
    p, a = j; f = M / f".miplib_cache/{p}.mps"; t = time.time()
    if a == "o":
        c = [sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "120", "--threads", "1"]
        e = base | dict(PYTHONPATH=V, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_T_MIP_SEED="1")
    else:
        c = [S + "/hdrv/hpres", str(f), "random_seed=1", "time_limit=120"]; e = base | {"HIGHS_PREDIAG": "1"} | ({"HIGHS_PRBORD": "len"} if a == "hl" else {})
    try: x = subprocess.run(c, env=e, capture_output=True, text=True, errors="replace", timeout=200); T = x.stdout + "\n" + x.stderr; rc = x.returncode
    except subprocess.TimeoutExpired as ex: T = (ex.stdout or b"").decode(errors="replace") + (ex.stderr or b"").decode(errors="replace"); rc = "timeout"
    L = [l[:400] for l in T.splitlines() if re.search(r"PREDIAG|^PRES |PRELCG P( pass|:)|PRBENUM b|PRBEXT:|MIP: presolve: rows", l) and "sub-MIP" not in l]
    return dict(p=p, a=a, rc=rc, sec=round(time.time() - t, 1), L=L[:80])
J = [(p, a) for p in P for a in ("h", "hl", "o") if (p, a) not in done and (M / f".miplib_cache/{p}.mps").exists()]
with ThreadPoolExecutor(int(W)) as E, open(O, "a") as g:
    for r in E.map(run, J): g.write(json.dumps(r) + "\n"); g.flush()
