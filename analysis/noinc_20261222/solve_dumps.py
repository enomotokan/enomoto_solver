"""noinc: 診断の腕 dump が書き出した根のサブ MIP (dump/<問題>/sub<番号>.mps) を、HiGHS 1.16.1 1T と当方の外側の求解 1T で解き比べる。
固定の選び方 (どちらでも解けない) と、サブ MIP を解く力 (外側の求解や HiGHS なら解ける) を分ける (slow_coll_20261219/hsfast.md 8.2 節と同じ)。
python3 solve_dumps.py 問題/sub番号,... [秒] → res_dumps.jsonl (続きから)、ログは logs_dumps/。OPENBLAS_NUM_THREADS=1。計測中の印を置く。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
ITEMS = sys.argv[1].split(","); TL = int(sys.argv[2]) if len(sys.argv) > 2 else 120
# 3 つ目の引数で当方の外側の求解の腕を選ぶ (HEAD5 の依頼: 外側の求解をサブ MIP の設定へ 1 つずつ近づけ、どれで解が消えるかを見る)。
# noprechain = 前処理の 1 スレッドの FJ + Local-MIP (PRECHAIN L) を止める (サブ MIP の中では回らない)
ARMS = {"noprechain": {"ENOMOTO_MIP_PRECHAIN": "0"}}
ARM = sys.argv[3] if len(sys.argv) > 3 else None
OUT = D / "res_dumps.jsonl"; LOGS = D / "logs_dumps"; LOGS.mkdir(exist_ok=True)
done = {(r["item"], r["solver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat noinc の書き出したサブ MIP の解き比べ\n")
try:
    env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env0["OPENBLAS_NUM_THREADS"] = "1"
    for it in ITEMS:
        mps = D / "dump" / f"{it}.mps"
        for solver in ((f"ours_{ARM}",) if ARM else ("highs", "ours")):
            if (it, solver) in done: continue
            env = dict(env0)
            if solver.startswith("ours"):
                env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_T_MIP_SEED"] = "1"
                if ARM: env.update(ARMS[ARM])
            else: env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{'highs' if solver == 'highs' else 'ours'}", str(mps), "--time-limit", str(TL), "--threads", "1"],
                                capture_output=True, text=True, env=env, timeout=TL * 3 + 120)
            lines = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(lines[-1]) if lines else {"error": pr.stdout[-300:]}
            with gzip.open(LOGS / f"{it.replace('/', '_')}_{solver}.log.gz", "wt") as f: f.write(pr.stdout + "\n" + pr.stderr)
            rec = {"item": it, "solver": solver, "tl": TL, "result": res, "wall": round(time.time() - t0, 1)}
            with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
            print(it, solver, res.get("status"), res.get("objective"), res.get("first_solution_time"), res.get("nodes"), flush=True)
finally:
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
