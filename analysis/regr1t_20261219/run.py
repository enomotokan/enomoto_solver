"""dano3_5 の 1T の退化の調べ (HEAD5 の依頼 2026-12-19)。b50c32e2b (rel240d の既定) と 1f2b738e2 (rel240e の既定) を
別の作業木 ../wt_<版> にビルドし (cargo build --release の lib_core.so を python/ に置く、pip install はしない)、
PYTHONPATH で切り替えて dano3_5 を 1 スレッド・種 1〜3・900 秒で解く。種ごとに 2 版を続けて回す (台の揺れを揃える)。
環境: OPENBLAS_NUM_THREADS=1、診断 ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_TRACE_INC=1 (道筋は変えない)。ソルバーは同時に 1 つ。
python3 run.py [版 ...] [--seeds 1,2,3] [--tl 900] [--tag 名] [--env K=V ...] → res.jsonl に足す (同じ (版, 種, tag) は飛ばす)。
標準エラーは logs/<tag>_<版>_s<種>.log.gz。"""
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
builds = a or ["b50c32e2b", "1f2b738e2"]
MPS = Path("/home/user/enomoto_solver/.miplib_cache/dano3_5.mps")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l); done.add((r["build"], r["seed"], r["tag"]))
cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
for seed in seeds:
    for b in builds:
        if (b, seed, tag) in done: continue
        wt = Path(f"/home/user/wt_{b}")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update({"PYTHONPATH": str(wt / "python"), "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_THREADS": "1",
                    "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_TRACE_INC": "1"})
        env.update(extra)
        t0 = time.time()
        with tempfile.TemporaryFile("w+") as ef:
            pr = subprocess.run([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MPS),
                                 "--time-limit", str(tl), "--threads", "1"], cwd=wt, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
            ef.seek(0); err = ef.read()
        with gzip.open(LOGS / f"{tag}_{b}_s{seed}.log.gz", "wt") as g: g.write(err)
        try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
        res.pop("trace", None)
        row = {"build": b, "seed": seed, "tag": tag, "env": extra, "tl": tl, "result": res, "wall": round(time.time() - t0, 1), "cpu": cpu}
        with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
        print(b, seed, tag, res.get("status"), res.get("time"), res.get("nodes"), res.get("bound"), flush=True)
