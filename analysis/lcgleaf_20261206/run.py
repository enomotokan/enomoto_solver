"""LCG の葉の LP の診断 (ENOMOTO_MIP_LCGLEAF_DIAG) の回し方 (analysis/racewait_20261206/run.py の写し):
LL_SRC=<コミット> python analysis/lcgleaf_20261206/run.py <スレッド数> <問題,...> <種,...> [上限秒 (既定 600)] [環境変数=値 ...]
- 今の既定で ENOMOTO_MIP_LOG=1 を付けて解き、stderr を logs/<問題>_t<スレッド>_s<種>_<版>[_<名>].log.gz に置く (コミットしない)。
- 結果は res.jsonl に 1 行ずつ足す。同じ (問題, スレッド, 種, 版, 名) の行があれば飛ばす (止めても続きから)。
- ソルバーは同時に 1 つ。上限 + 300 秒で打ち切って killed。"""
import gzip, json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

th = sys.argv[1]; probs = sys.argv[2].split(","); seeds = [int(s) for s in sys.argv[3].split(",")]
TL = int(sys.argv[4]) if len(sys.argv) > 4 and "=" not in sys.argv[4] else 600
extra = dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a)
NAME = os.environ.get("LL_NAME", "")
SRC = os.environ.get("LL_SRC", "?")
OUT = D / "res.jsonl"
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "fetch_error"): done.add((r["problem"], r["threads"], r["seed"], r["src"], r.get("name", "")))
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)

for p in probs:
    for seed in seeds:
        if (p, th, seed, SRC, NAME) in done: continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(extra); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = str(seed)
        env["ENOMOTO_MIP_TRACE_INC"] = "1"; env["ENOMOTO_MIP_LOG"] = "1"
        t0 = time.time(); killed = False
        with tempfile.TemporaryFile("w+") as ef:
            pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", th],
                                  cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
            while pr.poll() is None:
                time.sleep(0.5)
                if time.time() - t0 > TL + 300: pr.kill(); killed = True; break
            out, _ = pr.communicate()
            ef.seek(0); err = ef.read()
        with gzip.open(LOGS / f"{p}_t{th}_s{seed}_{SRC}{'_' + NAME if NAME else ''}.log.gz", "wt") as fo: fo.write(err)
        try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "threads": th, "seed": seed, "src": SRC, "name": NAME, "env": extra, "result": res,
                                "wall": round(time.time() - t0, 1), "cpu": CPU, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, th, seed, SRC, NAME, res.get("status"), res.get("time"), res.get("objective"), flush=True)
