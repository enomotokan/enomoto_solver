"""base/pool の比べ (HEAD5 の 2026-12-22 夜の依頼): python3 rc.py <問題> <種> [...] → res_rc.jsonl (続きから)。
1. 当方を ENOMOTO_MIP_DIAG_RECUTDUMP (ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT=1、木に入って 1 秒) 付きで解き、木が解く問題 base と、
   base にその時点のカットのプールの全部を行として足した pool を書き出す (書き出しの回の結果も orig として残す)。
2. base・pool・base + ENOMOTO_MIP_NO_CUT_AGING=1 (年齢でカットの行を外さない) を当方で解く。1T・600 秒・同じ種、打ち切り値・開始解なし。
書き出した MPS は終わったら消す (作り直せる)。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[2]
OUT = D / "res_rc.jsonl"
done = {(r["problem"], r["seed"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env0["OPENBLAS_NUM_THREADS"] = "1"
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
args = sys.argv[1:]
for p, s in zip(args[0::2], args[1::2]):
    s = int(s); pre = D / f"rcd_{p}_s{s}"
    arms = [("orig", WT / ".miplib_cache" / f"{p}.mps", {"ENOMOTO_MIP_DIAG_RECUTDUMP": str(pre), "ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT": "1"}),
            ("base", Path(f"{pre}_t1_base.mps"), {}), ("pool", Path(f"{pre}_t1_pool.mps"), {}),
            ("base_noage", Path(f"{pre}_t1_base.mps"), {"ENOMOTO_MIP_NO_CUT_AGING": "1"})]
    for arm, f, ex in arms:
        if (p, s, arm) in done: continue
        if not f.exists():
            if arm == "orig":
                sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb; rb.fetch(p, WT / ".miplib_cache")  # noqa: E702
            else:
                print(p, s, arm, "書き出しなし", flush=True); continue
        env = dict(env0); env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), **ex)
        t0 = time.time()
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "600", "--threads", "1"], env=env, capture_output=True, text=True, timeout=1000)
        res = None
        for l in reversed(pr.stdout.strip().splitlines()):
            if l.startswith("{"):
                try: res = json.loads(l); break
                except Exception: pass  # noqa: E701
        res = res or {"status": "crash", "rc": pr.returncode}; res.pop("solution", None)
        with gzip.open(D / f"rclog_{p}_s{s}_{arm}.log.gz", "wt") as g: g.write(pr.stderr)
        info = json.load(open(f"{pre}_t1_info.json")) if Path(f"{pre}_t1_info.json").exists() else None
        with open(OUT, "a") as g: g.write(json.dumps({"problem": p, "seed": s, "arm": arm, "src": SRC, "dump": info if arm == "orig" else None, "result": res, "wall": round(time.time() - t0, 1)}) + "\n")
        print(p, s, arm, res.get("status"), res.get("time"), res.get("nodes"), flush=True)
    for suf in ("base", "fix", "pool"):
        Path(f"{pre}_t1_{suf}.mps").unlink(missing_ok=True)
