"""前処理だけを通し、順の札で残りの大きさと手間がどう変わるかを数える: python3 pre.py <版の置き場> <並列> <問題の組: 14|240> <腕,...>。結果は pre.jsonl
腕 = <PRBORD>_<PRBENUM>[_<PREGD>] (0 = 既定の順、bm = 既定の列挙、bma = 列挙を探りの後)。1T・種 1・120 秒"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; V, W, G, A = sys.argv[1:5]; O = D / "pre.jsonl"
# HiGHS の順を当方の順に替えると残りの列が 5% 以上増えた 14 問 (losers_20261227/ordtab.txt)
P14 = "30n20b8 app1-1 cryptanalysiskb128n5obj14 cryptanalysiskb128n5obj16 decomp2 dws008-01 highschool1-aigio k1mushroom lectsched-5-obj neos-3216931-puriri physiciansched3-3 physiciansched6-2 rocI-4-11 rocII-5-11".split()
P = P14 if G == "14" else json.load(open(M / "analysis/rel240f_20261223/problems.json"))["all"]
done = {(r["p"], r["a"]) for r in map(json.loads, open(O))} if O.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_T_MIP_SEED="1")
def run(j):
    p, a = j; o, e, *g = a.split("_"); t = time.time(); x = {"ENOMOTO_MIP_PREGD": g[0]} if g else {}
    try: x = subprocess.run([sys.executable, str(D / "w1.py"), str(M / f".miplib_cache/{p}.mps")], env=base | dict(ENOMOTO_MIP_PRBORD=o, ENOMOTO_MIP_PRBENUM=e) | x, capture_output=True, text=True, errors="replace", timeout=300); T = x.stdout + x.stderr; rc = x.returncode
    except subprocess.TimeoutExpired as ex: T = (ex.stderr or b"").decode(errors="replace"); rc = "timeout"
    z = re.search(r"PRETIME total=(\S+) cores=\S+ m=(\d+) n=(\d+) nnz=(\d+) free=(\d+) ticks=(\S+)", T)
    q = [list(map(float, m)) for m in re.findall(r"PRELCG P: probing by the LCG engine: (\d+) of (\d+) binaries probed \((\d+) passes.*?\), (\d+) fixed, (\d+) bounds tightened, (\d+) pairs, (\d+) equiv.*?\(([\d.]+)s, ticks ([\d.e+]+)\)", T)]
    s = next((json.loads(l) for l in T.splitlines() if l.startswith("{") and '"status"' in l), None)
    return dict(p=p, a=a, rc=rc, wall=round(time.time() - t, 1), pre=z and [float(x) for x in z.groups()], P=q, why=re.findall(r"PRBORD h: probed (\d+) so far, (\d+) re-sorts, stop (\S.*)", T), solved=s and [s.get("status"), s.get("objective")], panic="panicked" in T, eqsub=[int(v) for v in re.findall(r"substituting (\d+) equivalent pairs before", T)])
J = [(p, a) for p in P for a in A.split(",") if (p, a) not in done and (M / f".miplib_cache/{p}.mps").exists()]
with ThreadPoolExecutor(int(W)) as E, open(O, "a") as g:
    for r in E.map(run, J): g.write(json.dumps(r) + "\n"); g.flush()
