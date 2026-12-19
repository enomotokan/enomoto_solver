"""今回だけ解が出た 4 問 (どれも Local-MIP) を、rel240c のときの既定 ENOMOTO_MIP_LSBOOST=od で回し直す: python lsb.py → lsb.jsonl。
4 スレッド・種 1・200 秒 (今回の最初の解は 7〜80 秒)。ログは残さず、最初の解の時刻と出し手だけ取る。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
for p in ["neos-2746589-doon", "neos-3656078-kumeu", "app1-2", "physiciansched3-3"]:
    for lsb in ["od"]:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_LSBOOST=lsb)
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, WT / ".miplib_cache")), "--time-limit", "200", "--threads", "4"],
                            cwd=WT, env=env, capture_output=True, text=True)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        inc = re.findall(r"new incumbent .*", pr.stderr)[:3]
        r = {"problem": p, "lsboost": lsb, "status": res.get("status"), "objective": res.get("objective"), "first": res.get("first_solution_time"), "inc": inc}
        open(D / "lsb.jsonl", "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(r, flush=True)
