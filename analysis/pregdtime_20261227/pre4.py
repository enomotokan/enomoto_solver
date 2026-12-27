"""効く 19 問 (変わった所から見る順の 13 問と PREGD=pgd の 7 問、重なりは gfd) の ×1・q1・q2 で、4 つの腕の前処理だけを通す: python3 pre4.py <版> <並列> <並び,...>。結果は pre4.jsonl。環境変数 ARMS・PS で腕と問題の一覧を替える"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; C = M / ".miplib_cache"; O = D / "pre4.jsonl"
ARM = dict(json.load(open(D / os.environ.get("ARMS", "arms.json")))); PS = json.load(open(D / os.environ.get("PS", "p19.json")))
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_T_MIP_SEED="1")
def perm(x):
    p, q = x; f = C / f"{p}__{q}.mps"
    if not f.exists(): subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(C / f"{p}.mps"), str(f), q[1:]], check=True, stdout=subprocess.DEVNULL)
def run(j):
    p, a = j; x = subprocess.run([sys.executable, str(M / "analysis/probeorder_20261227/w1.py"), str(C / f"{p}.mps")], env=base | ARM[a] | {"PYTHONPATH": sys.argv[1]}, capture_output=True, text=True, errors="replace"); T = x.stdout + x.stderr
    z = re.search(r"PRETIME total=(\S+) cores=\S+ m=(\d+) n=(\d+) nnz=(\d+) free=(\d+) ticks=(\S+)", T)
    return dict(p=p, a=a, rc=x.returncode, pre=z and [float(v) for v in z.groups()], P=[list(map(int, m)) for m in re.findall(r"by the LCG engine: (\d+) of (\d+) binaries probed \(\d+ passes.*?\), (\d+) fixed, \d+ bounds tightened, (\d+) pairs, (\d+) equiv", T)])
if __name__ == "__main__":
    Q = sys.argv[3].split(","); done = {(r["p"], r["a"]) for r in map(json.loads, open(O))} if O.exists() else set()
    with ThreadPoolExecutor(int(sys.argv[2])) as E, open(O, "a") as g:
        list(E.map(perm, [(p, q) for p in PS for q in Q if q != "x1"]))
        for r in E.map(run, [(p + ("" if q == "x1" else "__" + q), a) for q in Q for p in PS for a in ARM if (p + ("" if q == "x1" else "__" + q), a) not in done]): g.write(json.dumps(r) + "\n"); g.flush()
