"""1 問を版ごとに回す (analysis/regr1t_20261219/run.py の写し。ROOTLPP_EARLY の dano3_5 の比べ、HEAD5 の依頼 2026-12-19)。
版 <版> は作業木 ../wt_<版> (この作業木は "dev")。PYTHONPATH をその python/ に向けて回す (pip install はしない)。
環境: OPENBLAS_NUM_THREADS=1、診断 ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_TRACE_INC=1 (道筋は変えない)。ソルバーは同時に 1 つ。
python3 run.py [版 ...] [--prob 問題 (既定 dano3_5)] [--threads 1] [--seeds 1,2,3] [--tl 900] [--tag 名] [--env K=V ...]
→ res.jsonl に足す (同じ (問題, スレッド数, 版, 種, tag) は飛ばす)。標準エラーは logs/<問題>_<tag>_<版>_t<スレッド数>_s<種>.log.gz
(種 1 の最初の回だけ、名前の付け方を変える前の logs/dano3_5_early_dev_s1.log.gz)。"""
import gzip, json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
OUT = D / "res.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
a = sys.argv[1:]
def opt(name, dflt):
    if name in a:
        i = a.index(name); v = a[i + 1]; del a[i:i + 2]; return v
    return dflt
seeds = [int(s) for s in opt("--seeds", "1,2,3").split(",")]
tl = int(opt("--tl", "900")); tag = opt("--tag", "base")
extra = {}
while "--env" in a:
    k, v = opt("--env", "").split("=", 1); extra[k] = v
MPS_DIR = Path("/home/user/enomoto_solver/.miplib_cache")
PROB = opt("--prob", "dano3_5"); MPS = MPS_DIR / f"{PROB}.mps"
TH = opt("--threads", "1")
builds = a or ["dev"]
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l); done.add((r.get("prob", "dano3_5"), r.get("threads", "1"), r["build"], r["seed"], r["tag"]))
cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
for seed in seeds:
    for b in builds:
        if (PROB, TH, b, seed, tag) in done: continue
        wt = Path(f"/home/user/wt_{b}")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update({"PYTHONPATH": str(wt / "python"), "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_THREADS": TH,
                    "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_TRACE_INC": "1"})
        env.update(extra)
        t0 = time.time()
        with tempfile.TemporaryFile("w+") as ef:
            pr = subprocess.run([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MPS),
                                 "--time-limit", str(tl), "--threads", TH], cwd=wt, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
            ef.seek(0); err = ef.read()
        with gzip.open(LOGS / f"{PROB}_{tag}_{b}_t{TH}_s{seed}.log.gz", "wt") as g: g.write(err)
        try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
        res.pop("trace", None)
        row = {"prob": PROB, "threads": TH, "build": b, "seed": seed, "tag": tag, "env": extra, "tl": tl, "result": res, "wall": round(time.time() - t0, 1), "cpu": cpu}
        with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
        print(PROB, b, seed, tag, res.get("status"), res.get("time"), res.get("nodes"), res.get("bound"), flush=True)
