"""診断: 2 回目以降の P が途中で切れる 33 問で、前の回の後に変わった列とその隣を先に見る順 (ENOMOTO_MIP_DEBUG_PRBNBR=s) と今の順 (=n) を比べる:
python3 nbr.py <版> <並列>。結果は nbr.jsonl (前処理だけ、1T・種 1・120 秒)。1 回目の P は両方で同じなので、2 回目の P は同じ入力での比べになる"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; V, W = sys.argv[1:3]
R = [r for r in map(json.loads, open(D / "pre.jsonl")) if r["a"] == "0_bm"]; PS = []
for r in R:
    P = [q for q in r["P"] if q[1] > 0 and q[2] > 0]
    if any(q[0] / q[2] < 0.98 * (q[1] - q[3]) for q in P[1:]): PS.append(r["p"])
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_T_MIP_SEED="1")
def run(j):
    p, a = j; x = subprocess.run([sys.executable, str(D / "w1.py"), str(D.parents[1] / f".miplib_cache/{p}.mps")], env=base | dict(ENOMOTO_MIP_DEBUG_PRBNBR=a), capture_output=True, text=True, errors="replace", timeout=400); T = x.stdout + x.stderr
    q = [list(map(float, m)) for m in re.findall(r"PRELCG P: probing by the LCG engine: (\d+) of (\d+) binaries probed \((\d+) passes.*?\), (\d+) fixed, (\d+) bounds tightened, (\d+) pairs, (\d+) equiv.*?\(([\d.]+)s, ticks ([\d.e+]+)\)", T)]
    z = re.search(r"PRETIME total=(\S+) cores=\S+ m=(\d+) n=(\d+) nnz=(\d+) free=(\d+) ticks=(\S+)", T)
    return dict(p=p, a=a, rc=x.returncode, P=q, cls=[list(map(int, m)) for m in re.findall(r"PRBNBR: (\d+) of (\d+) rows changed; candidates changed (\d+), neighbors (\d+), others (\d+)", T)], pre=z and [float(v) for v in z.groups()], panic="panicked" in T)
with ThreadPoolExecutor(int(W)) as E, open(D / "nbr.jsonl", "w") as g:
    for r in E.map(run, [(p, a) for p in PS for a in "ns"]): g.write(json.dumps(r) + "\n"); g.flush()
