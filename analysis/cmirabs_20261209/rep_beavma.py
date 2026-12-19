"""beavma の AN・種 2・4T の誤答 (analysis/prelcgn_20261209 の 8 節) の再現を繰り返す。

使い方: python rep_beavma.py 作業木 回数 [CMIRABS の値 (既定は未設定)] [出力 jsonl]
環境は analysis/prelcgdef_20261209/run.py の AN と同じ (PRELCG=AN、LOG・TRACE_INC・LCGPROOF・DEBUG_PRETIME)。
最適値 383285 と 1e-6 (相対) を超えて食い違えば誤答と数える。
"""
import json, os, subprocess, sys, time
from pathlib import Path

WT = Path(sys.argv[1]); N = int(sys.argv[2])
ABS = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "-" else None
OUT = Path(sys.argv[4]) if len(sys.argv) > 4 else None
OPT = 383285.0
bad = 0
for i in range(N):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_PRELCG": "AN", "ENOMOTO_MIP_THREADS": "4", "ENOMOTO_T_MIP_SEED": "2", "ENOMOTO_MIP_LOG": "1",
                "ENOMOTO_MIP_TRACE_INC": "1", "ENOMOTO_MIP_LCGPROOF": "1", "ENOMOTO_MIP_DEBUG_PRETIME": "1"})
    if ABS is not None:
        env["ENOMOTO_MIP_CMIRABS"] = ABS
    t0 = time.time()
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache/beavma.mps"),
                         "--time-limit", "60", "--threads", "4"], cwd=WT, env=env, capture_output=True, text=True)
    try:
        r = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        r = {"status": "crash", "returncode": pr.returncode}
    obj = r.get("objective")
    wrong = r.get("status") == "optimal" and obj is not None and abs(obj - OPT) > 1e-6 * abs(OPT)
    bad += wrong
    rst = sum(1 for l in pr.stderr.splitlines() if l.startswith("MIP: restart ") and "(" in l)
    row = {"i": i, "abs": ABS, "status": r.get("status"), "objective": obj, "bound": r.get("bound"), "time": r.get("time"), "wrong": wrong,
           "restart_lines": rst, "wall": round(time.time() - t0, 1)}
    print(json.dumps(row), flush=True)
    if OUT:
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
print(f"wrong {bad} / {N}", flush=True)
