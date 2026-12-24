"""族ごとの比べで根の界が上がった腕が、木まで回して速いか: python3 analysis/gapnow_20261223/fam/tree.py → tree.jsonl (続きから)。1T・300 秒。"""
import atexit, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]; WT = ROOT.parent / "es_gapnow"
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
TL = 300
VI = {"ENOMOTO_MIP_VB_IMPL": "1"}; VR = {"ENOMOTO_MIP_VB_ROWIMPL": "1"}
JOBS = [("neos-595904", {"def": {}, "vbimpl": VI, "rowvb": {**VI, **VR}}, (1, 2, 3)),
        ("neos2", {"def": {}, "long": {"ENOMOTO_T_MIP_CUT_STALL": "40", "ENOMOTO_T_MIP_CUT_ROUNDS": "200"}, "rowvb": {**VI, **VR}}, (1, 2))]
MARK = ROOT / ".git" / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat gapnow fam tree\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") and MARK.unlink())
OUT = D / "tree.jsonl"; FULL = ROOT.parent / "gapnow_fam"; FULL.mkdir(exist_ok=True)
done = {(r["problem"], r["arm"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env0.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
for p, arms, seeds in JOBS:
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    for s in seeds:
        for a, ex in arms.items():
            if (p, a, s) in done: continue
            err = FULL / f"tree_{p}_{a}_s{s}.err"
            with open(err, "w") as f:
                r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                                   env=dict(env0, PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), **ex), stdout=subprocess.PIPE, stderr=f, text=True, cwd="/")
            res = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
            loops = re.findall(r"cut loop done: \d+ cuts added, (\d+) in LP.*?obj (\S+) -> (\S+)", err.read_text(errors="replace"))
            row = dict(problem=p, arm=a, seed=s, tl=TL, **{k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, loops=[[int(x), float(y), float(z)] for x, y, z in loops][:4])
            open(OUT, "a").write(json.dumps(row) + "\n"); print(row, flush=True)
print("all-done")
