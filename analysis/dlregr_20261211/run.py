"""DLREGR: 既定の ENOMOTO_MIP_DLSTRICT で academictimetablesmall・lectsched-5-obj の 4T が解なしになる退行の切り分け。
python run.py 出力.jsonl 秒 [設定,...] [スレッド,...] [種,...] [問題,...]
設定: def (既定) / 0 (DLSTRICT=0) / -X (既定の epwfszjl から文字 X だけ外す) / 任意の文字列 (=DLSTRICT の値)。
1T の回は 4 本並べ、4T の回は 1 本ずつ回す。出力に足すだけで、すでにある (問題, 設定, スレッド, 種, 秒) は飛ばす (途中から再開できる)。
各回の stderr (MIP-INC の履歴など) は logs/ に gz で残す (環境変数 DLREGR_TAG があれば名前の頭に付ける。別の版を PYTHONPATH で回すとき用)。OPENBLAS_NUM_THREADS=1。"""
import concurrent.futures as cf, gzip, json, os, subprocess, sys, time
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[1]
DEF = "epwfszjl"
OUT = D / sys.argv[1]
TL = int(sys.argv[2])
CFGS = (sys.argv[3] if len(sys.argv) > 3 else "def,0," + ",".join("-" + c for c in DEF)).split(",")
THS = [int(x) for x in (sys.argv[4] if len(sys.argv) > 4 else "4,1").split(",")]
SEEDS = [int(x) for x in (sys.argv[5] if len(sys.argv) > 5 else "1,2,3").split(",")]
PROBS = (sys.argv[6] if len(sys.argv) > 6 else "academictimetablesmall,lectsched-5-obj").split(",")
(D / "logs").mkdir(exist_ok=True)
TAG = os.environ.get("DLREGR_TAG", "")


def dl_value(cfg):
    if cfg == "def":
        return None
    if cfg.startswith("-"):
        return DEF.replace(cfg[1:], "")
    return cfg


def one(p, cfg, th, seed):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_TRACE_INC="1", OPENBLAS_NUM_THREADS="1")
    v = dl_value(cfg)
    if v is not None:
        env["ENOMOTO_MIP_DLSTRICT"] = v if v else "0"
    mps = WT / ".miplib_cache" / f"{p}.mps"
    t0 = time.time()
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                        cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 900)
    wall = time.time() - t0
    with gzip.open(D / "logs" / f"{TAG}{p}_{cfg}_t{th}_s{seed}_{TL}.log.gz", "wt") as f:
        f.write(pr.stderr)
    lines = [l for l in pr.stdout.splitlines() if l.startswith("{")]
    res = json.loads(lines[-1]) if lines else {"status": "crash", "rc": pr.returncode}
    tr = []
    for l in pr.stderr.splitlines():
        if l.startswith("MIP-INC "):
            _, t, z = l.split()[:3]; tr.append([float(t), float(z)])
    return {"problem": p, "cfg": cfg, "dl": v, "threads": th, "seed": seed, "tl": TL,
            "status": str(res.get("status") or "").lower(), "objective": res.get("objective"), "bound": res.get("bound"),
            "time": res.get("time"), "nodes": res.get("nodes"), "first_solution_time": res.get("first_solution_time"),
            "trace_n": len(tr), "trace_last": tr[-1] if tr else None, "wall": round(wall, 1), "rc": pr.returncode,
            "at": time.strftime("%m-%d %H:%M:%S")}


done = set()
if OUT.exists():
    for l in OUT.open():
        r = json.loads(l); done.add((r["problem"], r["cfg"], r["threads"], r["seed"], r["tl"]))


def put(r):
    with OUT.open("a") as f:
        f.write(json.dumps(r) + "\n")
    print(r["problem"], r["cfg"], f"t{r['threads']}", f"s{r['seed']}", r["status"], r["objective"], r["time"], r["trace_n"], flush=True)


for th in THS:
    jobs = [(p, c, th, s) for s in SEEDS for p in PROBS for c in CFGS if (p, c, th, s, TL) not in done]
    if th == 1:
        with cf.ThreadPoolExecutor(4) as ex:
            for r in ex.map(lambda a: one(*a), jobs):
                put(r)
    else:
        for a in jobs:
            put(one(*a))
