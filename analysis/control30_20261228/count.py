"""SPPHULL が働く問題を数える (P58 と rel240g の問題): python3 count.py [札の値 (既定 g)]。前処理の先頭の 1 行だけ要るので短い上限で走らせ、行が出たら止める。3 本並列、続きから回る"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = Path("/home/user/es_b"); T = Path("/tmp/claude-0/s/787853446234/scratchpad/cnt"); T.mkdir(exist_ok=True); H = sys.argv[1] if len(sys.argv) > 1 else "g"; OUT = D / f"count_{H}.jsonl"
sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
q = json.load(open(D / "../rel240g_20261228/problems.json"))["all"]; p58 = json.load(open(D / "../ticksec_20261225/p58.json"))
done = {json.loads(l)["p"] for l in open(OUT)} if OUT.exists() else set(); L = threading.Lock()
def one(p):
    here = M / ".miplib_cache" / f"{p}.mps"; src = here
    try:
        if not here.exists(): src = rb.fetch(p, T)
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_SPPHULL=H)
        P = subprocess.Popen([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(src), "--time-limit", "20", "--threads", "1"], env=env, cwd="/", stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        line = None; seen = 0; tm = threading.Timer(120, P.kill); tm.start()
        for l in P.stderr:
            seen += 1
            if "MIP: SPPHULL" in l: line = l.strip(); break
            if "PRELCG" in l or "root LP" in l: break  # 前処理の先頭を過ぎた
        P.kill(); P.wait(); tm.cancel(); r = dict(p=p, p58=p in p58, q240=p in q, line=line, seen=seen)
        if line: r["n"] = int(re.search(r"(\d+) continuous columns tightened", line)[1])
    except Exception as e: r = dict(p=p, err=str(e)[:200])
    if src != here: src.unlink(missing_ok=True)
    with L: open(OUT, "a").write(json.dumps(r) + "\n")
with ThreadPoolExecutor(3) as ex: list(ex.map(one, [p for p in dict.fromkeys(p58 + q) if p not in done]))
