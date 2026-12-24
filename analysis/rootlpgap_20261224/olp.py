"""当方の根の LP の値 (カットの前)。python3 olp.py 問題 札 秒の上限 [変数=値 ...]。`MIP: root LP size` の行が出たら止める。
作業木は環境変数 WT (既定 /home/user/es_g5b)。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
M = Path(__file__).resolve().parents[2]; WT = os.environ.get("WT", "/home/user/es_g5b")
def one(p, tag, tl, extra):
    if not (M / ".miplib_cache" / f"{p}.mps").exists(): sys.exit(f"{p}: MPS がない")
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", **extra)
    q = subprocess.Popen([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(tl), "--threads", "1"],
                         env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
    r, t0 = {"problem": p, "tag": tag, "env": extra}, time.time()
    for l in q.stderr:
        if m := re.search(r"clique extension: (\d+) rows extended, (\d+) nonzeros added.* (\d+) dominated", l): r["ext"] = [int(x) for x in m.groups()] + ["stopped at the cap" in l]
        if m := re.match(r"MIP: root LP (-?[\d.]+e[+-]?\d+|-?[\d.]+) \((\d+) iters, ([\d.]+)s", l): r.update(obj=float(m[1]), iters=int(m[2]), sec=float(m[3]))
        if m := re.match(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", l):
            r.update(rows=int(m[1]), cols=int(m[2]), nnz=int(m[3])); break
        if m := re.search(r"solve returned (\w+)", l): r["ret"] = m[1]
    q.kill(); q.wait(); r["wall"] = round(time.time() - t0, 1)
    return r
if __name__ == "__main__":
    print(json.dumps(one(sys.argv[1], sys.argv[2], float(sys.argv[3]), dict(a.split("=", 1) for a in sys.argv[4:]))), flush=True)
