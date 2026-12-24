"""試作の腕での 1T の決定性: python3 det.py <版の作業木> <出力> [並列]
同じ (問題, 種 1, 腕) を 2 回ずつ解き、時間切れでなく解き終えた組の状態・目的値・ノード数・根の下界・単体法の回数が一致するかを見る。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
T, M = "ENOMOTO_MIP_PATHTIGHT", "ENOMOTO_MIP_PATHMIX"
ARMS = {"tt": {T: "1"}, "tt2": {T: "2"}, "ttmix": {T: "1", M: "1"}}
PR = "exp-1-500-5-5 qnet1 dcmulti khb05250 beavma fiber p200x1188c ran14x18-disj-8 rout mik-250-20-75-4 supportcase26 neos-1456979".split()
def run(j):
    p, a, _ = j; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", **ARMS[a])
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", "120", "--threads", "1"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]; return json.loads(js[-1]) if js else {"status": "crash"}
J = [(p, a, i) for p in PR for a in ARMS for i in (0, 1)]
for p in PR: rb.fetch(p, MAIN / ".miplib_cache")
with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 4) as ex: R = dict(zip(J, ex.map(run, J)))
bad = lim = 0
with open(sys.argv[2], "w") as f:
    for p in PR:
        for a in ARMS:
            x, y = ({k: v for k, v in R[p, a, i].items() if k in ("status", "objective", "nodes", "root_bound", "lp_iterations", "simplex_iterations", "iterations")} for i in (0, 1))
            done = x["status"] == y["status"] == "optimal"; ok = x == y; lim += not done; bad += done and not ok
            print(p, a, "一致" if ok else ("不一致" if done else "時間切れ (比べない)"), x, "" if ok else y, file=f, flush=True)
    print(f"不一致 {bad} 組、解き終えず比べない {lim} 組、全 {len(PR) * len(ARMS)} 組", file=f)
