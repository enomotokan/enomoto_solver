"""根の LP が解けたら止める: python3 rlp.py <worktree> <問題> <上限秒> <札> [ENV=VAL ...]
1T・種 1 で解き、`root LP <値> (<反復> iters, <秒>s)` か `ROOTLP_SAFEBD` の行が出たら止める。ログは logs/rlp_<札>_<問題>.log.gz、
結果の 1 行を res_rlp.jsonl に足す (同じ札・問題があれば飛ばす)"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
WT, P, TL, TAG = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
OUT = D / "res_rlp.jsonl"
if OUT.exists() and any((r["tag"], r["problem"]) == (TAG, P) for r in map(json.loads, open(OUT))): sys.exit(0)
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
extra = dict(a.split("=", 1) for a in sys.argv[5:]); env.update(extra)
mps = MAIN / ".miplib_cache" / f"{P}.mps"
pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", "1"],
                      env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
t0 = time.time(); log = []; res = None
for l in pr.stderr:
    log.append(l)
    m = re.match(r"MIP: root LP (\S+) \((\d+) iters, ([0-9.]+)s\)", l)
    if m: res = {"value": float(m[1]), "iters": int(m[2]), "log_secs": float(m[3])}; break
    if "ROOTLP_SAFEBD" in l and "time limit" in l: res = {"value": None, "iters": None, "log_secs": None, "note": l.strip()}; break
wall = time.time() - t0
pr.kill(); pr.wait()
gzip.open(D / "logs" / f"rlp_{TAG}_{P}.log.gz", "wt").write("".join(log))
r = {"tag": TAG, "problem": P, "env": extra, "tl": TL, "wall": round(wall, 1), "root_lp": res, "race": [x.strip()[:200] for x in log if "G5SEQ" in x or "Root LP:" in x][-4:]}
open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(json.dumps(r, ensure_ascii=False), flush=True)
