"""P58 で、既定の最初の根のカットが時間の上限に着くか (= CUTPROG=n で道筋が変わりうるか) を、最初の CUTSTOP の行が出た所で止めて調べる。
SOLVER_WT=<作業木> python3 scanp58.py <出力.jsonl> <スレッド数> <種,...>   (制限 300 秒。済んだ行は飛ばす)
`n` は上限に着いた後だけ働くので、着かない問題の道筋は変わらない。到達 = ループの手間 ÷ 上限 (30 tick 秒)。CUTSTOP が出ずに終わった走は「根のカットなし」"""
import json, os, signal, subprocess, sys, time
from pathlib import Path
A = Path(__file__).resolve().parents[1]; WT = A.parent; SW = os.environ["SOLVER_WT"]; OUT = Path(sys.argv[1]); TH = sys.argv[2]
P = json.loads((A / "lcggain_20261208/p58.json").read_text())
got = {(r["p"], r["s"], r["th"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
for s in map(int, sys.argv[3].split(",")):
    for p in P:
        if (p, s, TH) in got: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=SW + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CUTSTOP_LOG="1", ENOMOTO_T_MIP_SEED=str(s))
        t0 = time.time(); c = None; end = None
        q = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "300", "--threads", TH],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True, errors="replace", start_new_session=True)
        for l in q.stdout:
            if l.startswith('{"status"'): end = json.loads(l).get("status")
            if l.startswith("CUTSTOP") and '"bg":false' in l: c = json.loads(l[8:]); break
        if q.poll() is None: os.killpg(q.pid, signal.SIGKILL)
        q.wait(); r = dict(p=p, s=s, th=TH, reason=(c or {}).get("reason", "根のカットなし"), end=end, tk=round((c or {}).get("tk_loop", 0) * 1e-9, 2), t_loop=(c or {}).get("t_loop"), rounds=(c or {}).get("rounds"), wall=round(time.time() - t0, 1))
        with open(OUT, "a") as o: o.write(json.dumps(r) + "\n")
        print(r, flush=True)
R = [json.loads(l) for l in OUT.read_text().splitlines()]
print(len(R), "走。時間の上限で止まった:", [(r["p"], r["s"], r["th"]) for r in R if r["reason"] == "time_cap"], "手間が大きい順:", sorted(((r["tk"], r["p"]) for r in R), reverse=True)[:6])
