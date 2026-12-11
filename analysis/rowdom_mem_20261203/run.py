"""ROWDOM のメモリの直しの確かめ: python run.py 問題:スレッド:印 [...] → res.jsonl。最大 RSS は子プロセスの ru_maxrss (resource.getrusage)。
呼び方は scripts/run_miplib_benchmark.py の --worker-ours (ENOMOTO_MIP_LOG=1、種 1)。印: def (今の既定)・r0 (`ENOMOTO_MIP_ROWDOM=0`)。秒は TL (既定 600)。"""
import json, os, resource, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = int(os.environ.get("TL", "600"))
EXTRA = {"def": {}, "r0": {"ENOMOTO_MIP_ROWDOM": "0"}}
OUT = D / "res.jsonl"
(D / "logs").mkdir(exist_ok=True)
for arg in sys.argv[1:]:
    prob, th, tag = arg.split(":")
    mps = rb.fetch(prob, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    env.update(EXTRA[tag])
    t0 = time.time()
    p = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", th],
                         cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = p.communicate(timeout=TL + 900)
    _, status, ru = os.wait4(p.pid, 0) if False else (None, p.returncode, resource.getrusage(resource.RUSAGE_CHILDREN))
    name = f"{prob}_t{th}_{tag}_tl{TL}"
    (D / "logs" / f"{name}.log").write_text(err)
    try:
        res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "rc": p.returncode}
    rd = [l for l in err.splitlines() if "ROWDOM" in l]
    row = {"name": name, "problem": prob, "threads": int(th), "tag": tag, "tl": TL, "result": res, "rc": p.returncode,
           "maxrss_mb_children_so_far": round(ru.ru_maxrss / 1024), "wall": round(time.time() - t0, 1), "rowdom": rd[-1][:300] if rd else None}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(name, res.get("status"), res.get("objective"), res.get("bound"), p.returncode, row["maxrss_mb_children_so_far"], rd[-1][:200] if rd else None, flush=True)
print("all-done")
