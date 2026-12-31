"""python3 krun.py 並列 部分(s|E) 打ち切り秒 出力.jsonl 問題 ... (「all」で 256 問)。診断を回し CHAINCNT の行を集める。E は既定で 300 秒解き、時間切れなら同じプロセスの中で終わりの暫定解から数える。済んだ問題は飛ばす"""
import sys, os, json, subprocess, time
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(D + "/../.."); PY = os.environ.get("CC_DIAG", "/home/user/es_cc/diag"); N, PT, TL, OUT = int(sys.argv[1]), sys.argv[2], float(sys.argv[3]), sys.argv[4]
W = """import sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, *_ = bh._read_our_model(Path(sys.argv[1])); m.solve(None, False, float(sys.argv[2]), 1e-4, None, 1)"""
P = sys.argv[5:]; P = [json.loads(l)["p"] for l in open(R + "/analysis/chaincnt_20261231/cntc.jsonl")] if P == ["all"] else P
done = {json.loads(l)["p"] for l in open(OUT)} if os.path.exists(OUT) else set()
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=PY, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=os.environ.get("KSEED", "1"), ENOMOTO_MIP_DEBUG_CHAINCNT="1e8", ENOMOTO_MIP_COMPSPLIT="0", ENOMOTO_MIP_DEBUG_CHAINCNT_PART=PT)
    env["ENOMOTO_MIP_TRACE_INC"] = "1"
    t = time.time()
    try: r = subprocess.run([sys.executable, "-c", W, f"{R}/.miplib_cache/{p}.mps.gz", "300" if PT == "E" else "3000"], env=env, capture_output=True, text=True, timeout=TL).stderr
    except subprocess.TimeoutExpired as e: r = (e.stderr or b"").decode()
    L = [json.loads(l[9:]) for l in r.splitlines() if l.startswith("CHAINCNT ")]; inc = [l.split()[2] for l in r.splitlines() if l.startswith("MIP-INC ")][-1:]; w = round(time.time() - t, 1)
    with open(OUT, "a") as f:
        for l in L: f.write(json.dumps(dict(p=p, **l)) + "\n")
        f.write(json.dumps(dict(p=p, kind="end", runs=len(L), wall=w, inc=float(inc[0]) if inc else None, err="" if L else r[-200:])) + "\n")
with ThreadPoolExecutor(N) as ex: list(ex.map(one, [p for p in P if p not in done]))
