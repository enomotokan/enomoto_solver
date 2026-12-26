"""ENOMOTO_MIP_DET1T の J (1 スレッドの根の FJ の上限を手間で数える) の P58 1T の計測 (HEAD5 の依頼 2026-12-25)。
リポジトリの根から: P58_SEEDS=1 RP_RANGE=0:58 python3 analysis/det1tfj_20261225/run_p58.py [秒の区切り]
腕: R (J なし、DET1T=onilkWPFGR)・J (DET1T=onilkWPFGRJ)。問題ごとに腕を続けて、順を交互に替えて解く。600 秒。止まったら同じコマンドで続きから。
台本は analysis/det1tfg_20261222/run_p58.py の写し。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CFGS = {"R": {"ENOMOTO_MIP_DET1T": "onilkWPFGR"}, "J": {"ENOMOTO_MIP_DET1T": "onilkWPFGRJ"}}
TH, TL = "1", 600.0
STOP = float(sys.argv[1]) if len(sys.argv) > 1 else None
SEEDS = [int(s) for s in os.environ.get("P58_SEEDS", "1").split(",")]
probs = json.load(open(WT / "analysis/actc2_20261210/shards.json"))["P58"]
a, b = (int(x) for x in os.environ.get("RP_RANGE", f"0:{len(probs)}").split(":"))
M = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat det1tfj p58\n")
t_start = time.time()


def solve(p, mps, c, env_add, seed, log):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(env_add); env["ENOMOTO_MIP_THREADS"] = TH; env["ENOMOTO_T_MIP_SEED"] = str(seed); env["OPENBLAS_NUM_THREADS"] = "1"
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", TH],
                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE if log else subprocess.DEVNULL, text=True, timeout=TL + 300)
        out, err = pr.stdout, pr.stderr
    except subprocess.TimeoutExpired:
        out, err = "", ""
    if log and err:
        with gzip.open(D / "logs" / f"{p}_{c}_s{seed}.log.gz", "wt") as f:
            f.write(err)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash"}  # noqa: BLE001
    return {"problem": p, "th": TH, "cfg": c, "seed": seed, "tl": TL, "status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes"),
            "obj": res.get("objective"), "bound": res.get("bound"), "first_sol_time": res.get("first_solution_time"),
            "first_sol_obj": res.get("first_solution_objective"), "wall": round(time.time() - t0, 2)}


try:
    for seed in SEEDS:
        OUT = D / f"res_p58{os.environ.get('TAG', '')}_s{seed}_{a}_{b}.jsonl"
        done = {}
        if OUT.exists():
            for l in OUT.read_text().splitlines():
                if l.strip():
                    r = json.loads(l); done[(r["problem"], r["cfg"])] = r
        cfgs = list(CFGS)
        for i in range(a, b):
            p = probs[i]
            need = [c for c in cfgs if (p, c) not in done]
            if not need or p in os.environ.get("SKIP", "").split():
                continue
            if STOP is not None and time.time() - t_start > STOP:
                print("区切りの時間を過ぎたので止める"); raise SystemExit
            mps = rb.fetch(p, WT / ".miplib_cache")
            for c in cfgs[i % 2:] + cfgs[:i % 2]:
                if (p, c) in done: continue
                row = solve(p, mps, c, CFGS[c], seed, False)
                done[(p, c)] = row
                with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
                print(seed, p, c, row["status"], row["time"], row["nodes"], flush=True)
    print("all-done")
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
