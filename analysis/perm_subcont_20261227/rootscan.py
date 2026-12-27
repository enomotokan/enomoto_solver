"""根のサブ MIP の数え (作る前の見込み)。P58 × (×1・q1・q2) を木の始まり (TRSTAT の tree start) で止め、サブ MIP の行と FRAG の行を集める。
python3 rootscan.py <作業木> <先.jsonl> [並列数 4]。腕 def は既定、d は SUBCONT=d、ceil は根のサブ MIP のノードの上限と解なしの上限 (250) を外した形 (手間の期限 7% はそのまま)。
道筋だけを見る (秒は比べない) ので並列に回す。"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
WT = Path(sys.argv[1]); OUT = Path(sys.argv[2]); NP = int(sys.argv[3]) if len(sys.argv) > 3 else 4
R = Path(__file__).resolve().parents[2]; C = R / ".miplib_cache"
P = list(dict.fromkeys(x[0] for x in json.load(open(R / "analysis/frac_20261226/jobs_qstd_t1.json"))))
if os.environ.get("SC_P"): P = os.environ["SC_P"].split(",")  # 問題を選ぶとき
ARMS = {"def": {}, "ceil": {"ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP": "0", "ENOMOTO_T_MIP_SUBMIP_NODES_MULT_ROOT": "40"}, "d": {"ENOMOTO_MIP_SUBCONT": "d"}, "a": {"ENOMOTO_MIP_SUBCONT": "a"}}
if len(sys.argv) > 4: ARMS = {a: ARMS[a] for a in sys.argv[4].split(",")}
done = {(r["p"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_FRAG_DIAG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
LK = threading.Lock()
def go(j):
    p, a = j
    if (p, a) in done: return
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(C / f"{p}.mps"), "--time-limit", "60", "--threads", "1"], env=dict(env0, **ARMS[a]), cwd="/", stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    sub, tree, cont = [], None, []; t0 = time.time()
    for l in pr.stderr:
        if l.startswith("MIP:   sub-MIP: "):
            m = re.search(r"sub-MIP: (\d+) free.*status (\w+), nodes (\d+), objective (\S+), bound (\S+), .*TICKS cpu ([\d.]+)", l)
            if m: sub.append([int(m[1]), m[2], int(m[3]), m[4], m[5], float(m[6])])
        elif l.startswith("FRAG: ") and sub and len(sub[-1]) == 6:
            m = re.search(r'label "(.*?)" .*hash (\w+) inc (\S+)', l); sub[-1] += [m[1], m[2], m[3]] if m else []
        elif "SUBCONT: cont" in l:
            cont.append(l.strip()[8:])
        elif "tree start outer" in l:
            tree = l.strip(); pr.kill(); break
    out = pr.stdout.read(); pr.wait()
    with LK: open(OUT, "a").write(json.dumps({"p": p, "arm": a, "wall": round(time.time() - t0, 1), "tree": tree, "out": out[-300:], "cont": cont, "sub": sub}) + "\n")
with ThreadPoolExecutor(NP) as ex: list(ex.map(go, [(p, a) for p in P for a in ARMS]))
