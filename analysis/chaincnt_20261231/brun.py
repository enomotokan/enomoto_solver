"""B (手の当たり): 診断 ENOMOTO_MIP_DEBUG_CHAINCNT=W を回し、CHAINCNT の行を集める。python3 brun.py 並列 W 出力.jsonl 問題 ...
A の終わりの解 (/home/user/es_cc/sol/<問題>.x) があれば点 final に使う。CC_PART: l = Local-MIP の腕、f = FJ の腕、x = f1x も。成分の分解は切る (最初の小さい成分だけを数えて終わるため)。版は CC_DIAG (既定 /home/user/es_cc/diag)"""
import sys, os, json, subprocess, time
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(D + "/../.."); PY = os.environ.get("CC_DIAG", "/home/user/es_cc/diag"); SOL = "/home/user/es_cc/sol"
W = """import sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, *_ = bh._read_our_model(Path(sys.argv[1])); m.solve(None, False, 3000.0, 1e-4, None, 1)"""
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=PY, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DEBUG_CHAINCNT=sys.argv[2], ENOMOTO_MIP_COMPSPLIT="0", ENOMOTO_MIP_DEBUG_CHAINCNT_PART=os.environ.get("CC_PART", "lf"))
    if os.path.exists(f"{SOL}/{p}.x"): env["ENOMOTO_MIP_START_FILE"] = f"{SOL}/{p}.x"
    t = time.time(); T = float(os.environ.get("CC_TL", "2400"))
    try: r = subprocess.run([sys.executable, "-c", W, f"{R}/.miplib_cache/{p}.mps.gz"], env=env, capture_output=True, text=True, timeout=T).stderr
    except subprocess.TimeoutExpired as e: r = (e.stderr or b"").decode()
    L = [json.loads(l[9:]) for l in r.splitlines() if l.startswith("CHAINCNT ")]; st = [l for l in r.splitlines() if "tart" in l and "feasible" in l or "accepted" in l]
    with open(sys.argv[3], "a") as f:
        for l in L: f.write(json.dumps(dict(p=p, w=float(sys.argv[2]), **l)) + "\n")
        f.write(json.dumps(dict(p=p, w=float(sys.argv[2]), kind="end", runs=len(L), wall=round(time.time() - t, 1), start=st[:2], err="" if L else r[-200:])) + "\n")
if __name__ == "__main__":
    with ThreadPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(one, sys.argv[4:]))
