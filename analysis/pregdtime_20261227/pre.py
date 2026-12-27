"""P58 と大きさの変わる 8 問の ×1・q1・q2 で、PREGD=pgd が前処理の結果を変えるかを数える (前処理だけ、1T・種 1・120 秒): python3 pre.py <版> <並列>。結果は pre.jsonl。並べ替えも作る"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; C = M / ".miplib_cache"; V, W = sys.argv[1:3]; O = D / "pre.jsonl"
P8 = "neos-4722843-widden piperout-08 neos-3216931-puriri gfd-schedulen180f7d50m30k18 neos-3656078-kumeu app1-1 mzzv42z square47".split()
P58 = sorted({j[0].split("__")[0] for j in json.load(open(M / "analysis/frac_20261226/jobs_oq_t1.json"))})
def perm(x):
    p, q = x; f = C / f"{p}__q{q}.mps"
    if not f.exists(): subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(C / f"{p}.mps"), str(f), str(q)], check=True, stdout=subprocess.DEVNULL)
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_T_MIP_SEED="1")
def run(j):
    p, a = j; x = subprocess.run([sys.executable, str(M / "analysis/probeorder_20261227/w1.py"), str(C / f"{p}.mps")], env=base | ({"ENOMOTO_MIP_PREGD": "pgd"} if a == "pgd" else {}), capture_output=True, text=True, errors="replace"); T = x.stdout + x.stderr
    z = re.search(r"PRETIME total=(\S+) cores=\S+ m=(\d+) n=(\d+) nnz=(\d+) free=(\d+) ticks=(\S+)", T)
    return dict(p=p, a=a, rc=x.returncode, pre=z and [float(v) for v in z.groups()], sub=[int(v) for v in re.findall(r"substituting (\d+) equivalent pairs before", T)], status=(re.findall(r'"status": "(\w+)"', T) or [None])[0])
PS = list(dict.fromkeys(P8 + P58)); done = {(r["p"], r["a"]) for r in map(json.loads, open(O))} if O.exists() else set()
with ThreadPoolExecutor(int(W)) as E, open(O, "a") as g:
    list(E.map(perm, [(p, q) for p in PS for q in (1, 2)]))
    for r in E.map(run, [(p + s, a) for p in PS for s in ("", "__q1", "__q2") for a in ("def", "pgd") if (p + s, a) not in done]): g.write(json.dumps(r) + "\n"); g.flush()
