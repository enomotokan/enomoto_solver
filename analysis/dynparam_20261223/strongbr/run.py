"""強分枝の打ち切り (試作 D、analysis/dynparam_20261223/strongbr.md) の計測。
python3 -I sbrun.py <作業木> <出力 jsonl> <問題,...> <腕,...> <種,...> <秒> <スレッド,...>
同じ (問題, 種, スレッド) の腕は続けて回す。腕の順は (問題, 種) ごとに回す (偏りを避ける)。済んだ行は飛ばす。
どの腕も ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_DYNCOUNT=1 (数えるだけ)。OPENBLAS_NUM_THREADS=1。drop_caches はしない。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(sys.argv[1]); OUT = Path(sys.argv[2])
PROBS = sys.argv[3].split(","); ARMS = sys.argv[4].split(","); SEEDS = [int(x) for x in sys.argv[5].split(",")]
TL = int(sys.argv[6]); THS = [int(x) for x in sys.argv[7].split(",")]
LOGS = Path(os.environ.get("SB_LOGS", str(OUT.parent / "logs_sb"))); LOGS.mkdir(parents=True, exist_ok=True)
ENV = {
    "def": {},
    "lah": {"ENOMOTO_T_MIP_SB_LOOKAHEAD": "4.5"}, "lad": {"ENOMOTO_T_MIP_SB_LOOKAHEAD": "18"},
    "mch": {"ENOMOTO_T_MIP_SB_MAXCAND": "50"}, "mcd": {"ENOMOTO_T_MIP_SB_MAXCAND": "200"},
    "sbs": {"ENOMOTO_MIP_SBSTOP": "1"}, "sbn": {"ENOMOTO_MIP_SBSTOP": "n"}, "pl0": {"ENOMOTO_MIP_PLSB": "0"},
}
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
dirty = subprocess.run(["git", "-C", str(WT), "status", "--porcelain", "--", "src"], capture_output=True, text=True).stdout.strip()
if dirty: commit += "+dirty"
done = {(r["problem"], r["arm"], r["seed"], r["threads"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
cache = WT / ".miplib_cache"
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
k = 0
for p in PROBS:
    mps = cache / f"{p}.mps"
    if not mps.exists(): mps = rb.fetch(p, cache)
    for s in SEEDS:
        for th in THS:
            arms = ARMS[k % len(ARMS):] + ARMS[:k % len(ARMS)]; k += 1
            for a in arms:
                if (p, a, s, th) in done: continue
                env = {kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")}
                env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(s),
                           ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DYNCOUNT="1", **ENV[a])
                t0 = time.time()
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL),
                                     "--threads", str(th)], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
                res = json.loads(js[-1]) if js else {"status": "crash", "rc": pr.returncode, "err": pr.stderr[-400:]}
                res.pop("x", None); res.pop("trace", None)
                dc = [l for l in pr.stderr.splitlines() if l.startswith("DYNCOUNT ")]
                dyn = json.loads(dc[-1][9:]) if dc else None
                sbl = [l for l in pr.stderr.splitlines() if l.startswith("MIP: SBSTOP")]
                rec = {"problem": p, "arm": a, "seed": s, "threads": th, "tl": TL, "commit": commit, "cpu": CPU, "result": res, "dyn": dyn,
                       "sbstop": sbl[-4:], "wall": round(time.time() - t0, 1), "load": [round(x, 2) for x in os.getloadavg()], "at": time.strftime("%m-%d %H:%M:%S")}
                with gzip.open(LOGS / f"{p}_{a}_s{s}_t{th}.log.gz", "wt") as f: f.write(pr.stderr)
                with open(OUT, "a") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(p, a, s, th, res.get("status"), res.get("time"), res.get("nodes"), json.dumps(dyn) if dyn else "", flush=True)
print("ALLDONE")
