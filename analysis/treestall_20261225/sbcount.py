"""根の最初の分枝の前に小数の整数列を両側解き (ENOMOTO_MIP_SBCAND_LOG=full、最大 200 本・60 秒)、下界が上がる列を数える。
python3 sbcount.py <出力の jsonl> 問題...  600 秒の設定で始め、SBFULLEND が出たら自分の始めた走を止める。SOLVER_WT = 作業木"""
import sys, os, json, subprocess, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; SW = os.environ["SOLVER_WT"]
out = Path(sys.argv[1])
for p in sys.argv[2:]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=SW + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_SBCAND_LOG="full")
    q = subprocess.Popen([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(R / f".miplib_cache/{p}.mps"), "--time-limit", "600", "--threads", "4"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True, errors="replace")
    t0 = time.time(); rows = []; end = None
    for l in q.stdout:
        if "SBFULLEND" in l: end = l.split("SBFULLEND", 1)[1].strip(); break
        if "SBFULL " in l: rows.append(l.split("SBFULL ", 1)[1].strip())
    q.kill(); q.wait()
    with open(out, "a") as f: f.write(json.dumps(dict(problem=p, sec=round(time.time() - t0, 1), end=end, rows=rows)) + "\n")
    print(p, len(rows), end, rows[:2], flush=True)
