"""当方の側の順: 既存の札 PRBORD=s (順位の和の並べ方)・PRBENUM=bma (列挙を探りの後) を前処理だけで比べる: python3 ordours.py <版の置き場> <並列>。結果は ordours.jsonl (最後の前処理の行・列・P の行)"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; V, W = sys.argv[1:3]; O = D / "ordours.jsonl"
P = "ex9 ex10 k1mushroom highschool1-aigio physiciansched3-3 supportcase33 roi5alpha10n8 app1-2 app1-1 decomp2 30n20b8 rocII-5-11 neos-3216931-puriri dws008-01 lectsched-5-obj cryptanalysiskb128n5obj14 physiciansched6-2 rail01 neos-5104907-jarama mzzv11 mzzv42z bab6 supportcase10 turama".replace("turama","neos-3555904-turama").split()
A = {"def": {}, "s": {"ENOMOTO_MIP_PRBORD": "s"}, "a": {"ENOMOTO_MIP_PRBENUM": "bma"}, "as": {"ENOMOTO_MIP_PRBORD": "s", "ENOMOTO_MIP_PRBENUM": "bma"}}
done = {(r["p"], r["a"]) for r in map(json.loads, open(O))} if O.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_T_MIP_SEED="1")
def run(j):
    p, a = j; t = time.time()
    try: x = subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(M / f".miplib_cache/{p}.mps"), "--time-limit", "120", "--threads", "1"], env=base | A[a], capture_output=True, text=True, errors="replace", timeout=200); T = x.stdout + x.stderr
    except subprocess.TimeoutExpired as ex: T = (ex.stderr or b"").decode(errors="replace")
    L = [l[:330] for l in T.splitlines() if re.search(r"PRELCG P: prob|MIP: presolve: rows|ORBPP_REPROBE: ", l)]
    return dict(p=p, a=a, sec=round(time.time() - t, 1), L=L)
with ThreadPoolExecutor(int(W)) as E, open(O, "a") as g:
    for r in E.map(run, [(p, a) for p in P for a in A if (p, a) not in done]): g.write(json.dumps(r) + "\n"); g.flush()
