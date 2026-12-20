"""coll2017 で 0.2.1 は解けたが既定 (1219e19da) は 600 秒で解けなかった問題の調べ (HEAD5 の依頼 2026-12-19)。
python3 run.py 問題 腕[,腕...] 種[,種...] [スレッド 4] [上限 600]
腕は ARMS の名前か `inst:<置き場>` (pip install --target した置き場を PYTHONPATH の先頭に置く)。`env:名=値` を `+` でつなげて足せる
(例 `tip+env:ENOMOTO_MIP_RCROW=0`)。結果は res_<問題>.jsonl に足す (同じ 腕・種・スレッド・上限 の行があれば飛ばす)。
計測の形は analysis/coll2017_20261219/run.py と同じ (run_miplib_benchmark.py の worker、ENOMOTO_T_MIP_SEED、OPENBLAS 1 本、暫定解の記録)。
"""
import json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAIN = HERE.parents[1]
S = "/tmp/claude-0/s/215476298424/scratchpad"
ARMS = {
    "c1219": (sys.executable, None),  # 計測の作業木 ../es_coll (1219e19da、pip install -e)
    "tip": (sys.executable, f"{S}/inst-tip"),
    "v021": ("/home/user/es_coll/.v021env/bin/python", None),
}
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

prob, arms, seeds = sys.argv[1], sys.argv[2].split(","), [int(s) for s in sys.argv[3].split(",")]
th = sys.argv[4] if len(sys.argv) > 4 else "4"
tl = float(sys.argv[5]) if len(sys.argv) > 5 else 600.0
out = HERE / f"res_{prob}.jsonl"
done = set()
if out.exists():
    for l in open(out):
        r = json.loads(l); done.add((r["arm"], r["seed"], r["threads"], r["tl"]))
mps = rb.fetch(prob, Path("/home/user/es_coll/.miplib_cache"))
for arm in arms:
    for seed in seeds:
        if (arm, seed, th, tl) in done: continue
        base, *extra = arm.split("+")
        py, pp = (sys.executable, base[5:]) if base.startswith("inst:") else ARMS[base]
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") and k != "PYTHONPATH"}
        if pp: env["PYTHONPATH"] = pp
        for e in extra:
            k, v = e[4:].split("=", 1); env[k] = v
        env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_TRACE_INC="1", OPENBLAS_NUM_THREADS="1")
        t0 = time.time()
        pr = subprocess.run([py, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th],
                            cwd="/", env=env, capture_output=True, text=True, timeout=tl + 300)
        try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "crash", "returncode": pr.returncode, "err": pr.stderr[-500:]}  # noqa: BLE001
        res["trace"] = [[float(t), float(z)] for _, t, z in (l.split() for l in pr.stderr.splitlines() if l.startswith("MIP-INC ") and len(l.split()) == 3)]
        with open(out, "a") as f:
            f.write(json.dumps({"problem": prob, "arm": arm, "seed": seed, "threads": th, "tl": tl, "result": res, "wall": round(time.time() - t0, 1),
                                "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(prob, arm, seed, th, res.get("status"), res.get("time"), res.get("objective"), res.get("bound"), res.get("nodes"), flush=True)
