"""P58 のうち、PRBEXT2=ef で変わる延長 (列の探りの延長、最初でない P の行の列挙の延長) が既定で動く問題を拾う (README 9.4 節)。
リポジトリの根で: OPENBLAS_NUM_THREADS=1 python3 analysis/det1tfg_20261222/prbext/p58_detect.py
既定・1T・種 1・30 秒 (前処理の延長を見るだけ)・ログあり。出力 p58_detect.jsonl (止めても続きから回る)"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
probs = json.load(open(WT / "analysis/actc2_20261210/shards.json"))["P58"]
OUT = D / "p58_detect.jsonl"
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
M = WT / ".git/measuring"
M.write_text(f"pid {os.getpid()}\nwhat prbext p58 detect\n")
try:
    for p in probs:
        if p in done:
            continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1"})
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "30", "--threads", "1"],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=400)
            err = pr.stderr
        except Exception as e:
            err = f"ERR {e}"
        sweep = [l for l in err.splitlines() if "PRBEXT: the column sweep runs past" in l]
        enum = [l for l in err.splitlines() if "PRBEXT: the enumeration runs past" in l]
        row = {"problem": p, "sweep": len(sweep), "enum_first": sum("first P true" in l for l in enum), "enum_later": sum("first P false" in l for l in enum), "lines": (sweep + enum)[:4]}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, row["sweep"], row["enum_first"], row["enum_later"], flush=True)
finally:
    M.unlink(missing_ok=True)
print("all-done")
