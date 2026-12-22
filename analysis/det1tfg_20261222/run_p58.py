"""試作 ENOMOTO_MIP_DET1T の F (CUTFLAT の秒を手間で)・G (木の中の再スタートのガード KR の秒を手間で) の P58 1T の計測 (HEAD5 の依頼 2026-12-22)。
リポジトリの根から: P58_SEEDS=1 RP_RANGE=0:58 python3 analysis/det1tfg_20261222/run_p58.py [秒の区切り]
- 腕: def (既定)、F (DET1T=onilkWPF)、FG (DET1T=onilkWPFG)、FG_log (FG に ENOMOTO_MIP_LOG=1。FG が解けた問題だけ。ログの有無でノード数が
  そろうかの確かめ。分かれた問題が、次に直す秒の判断の手がかり)。
- 問題は P58 (analysis/actc2_20261210/shards.json の "P58")、1 スレッド、600 秒。種は P58_SEEDS (例 "1" や "1,2")、RP_RANGE で分担。
- 問題ごとに腕を続けて解く (def・F・FG の順は問題ごとに回す。FG_log は FG の後)。res_p58_s<種>_<始め>_<終わり>.jsonl に 1 行ずつ足し、
  同じ (問題, 腕) があれば飛ばす (止まったら同じコマンドで続きから)。FG_log の標準エラーは logs/ に gzip で残す (コミットしない、要るものだけ tar にする)。
- 解き方は analysis/pre1tfj_infeas_20261220/run_o.py と同じ (scripts/run_miplib_benchmark.py --worker-ours、ENOMOTO_ を外して腕の設定だけ足す)。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CFGS = {"def": {}, "F": {"ENOMOTO_MIP_DET1T": "onilkWPF"}, "FG": {"ENOMOTO_MIP_DET1T": "onilkWPFG"}}
LOGC = ("FG_log", {"ENOMOTO_MIP_DET1T": "onilkWPFG", "ENOMOTO_MIP_LOG": "1"})
TH, TL = "1", 600.0
STOP = float(sys.argv[1]) if len(sys.argv) > 1 else None
SEEDS = [int(s) for s in os.environ.get("P58_SEEDS", "1").split(",")]
probs = json.load(open(WT / "analysis/actc2_20261210/shards.json"))["P58"]
a, b = (int(x) for x in os.environ.get("RP_RANGE", f"0:{len(probs)}").split(":"))
(D / "logs").mkdir(exist_ok=True)
M = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat det1tfg p58\n")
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
        OUT = D / f"res_p58_s{seed}_{a}_{b}.jsonl"
        done = {}
        if OUT.exists():
            for l in OUT.read_text().splitlines():
                if l.strip():
                    r = json.loads(l); done[(r["problem"], r["cfg"])] = r
        cfgs = list(CFGS)
        for i in range(a, b):
            p = probs[i]
            need = [c for c in cfgs if (p, c) not in done]
            fg = done.get((p, "FG"))
            if not need and (fg is None or fg["status"] != "optimal" or (p, LOGC[0]) in done):
                continue
            if STOP is not None and time.time() - t_start > STOP:
                print("区切りの時間を過ぎたので止める"); raise SystemExit
            mps = rb.fetch(p, WT / ".miplib_cache")
            for c in cfgs[i % 3:] + cfgs[:i % 3]:
                if (p, c) in done: continue
                row = solve(p, mps, c, CFGS[c], seed, False)
                done[(p, c)] = row
                with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
                print(seed, p, c, row["status"], row["time"], row["nodes"], flush=True)
            if done[(p, "FG")]["status"] == "optimal" and (p, LOGC[0]) not in done:
                row = solve(p, mps, LOGC[0], LOGC[1], seed, True)
                done[(p, LOGC[0])] = row
                with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
                print(seed, p, LOGC[0], row["status"], row["time"], row["nodes"], "same" if row["nodes"] == done[(p, "FG")]["nodes"] else "DIFF", flush=True)
    print("all-done")
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
