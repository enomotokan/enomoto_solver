"""書き換えた MPS を既定で直列に走らせる (診断。src は変えない): python3 runmps.py <作業木> <秒> 札=MPS ... → runmps.jsonl と logs/。4T、種 1、相対ギャップ 1e-4。"""
import gzip, json, os, subprocess, sys, atexit
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path(sys.argv[1]).resolve(); TL = sys.argv[2]; (D / "logs").mkdir(exist_ok=True)
MK = Path(subprocess.run(["git", "-C", str(D), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"; MK.write_text(f"pid {os.getpid()}\nwhat oracle runmps\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_REL_GAP="1e-4", ENOMOTO_MIP_THREADS="4")
for a in sys.argv[3:]:
    t, f = a.split("=", 1); q = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(Path(f).resolve()), "--time-limit", TL, "--threads", "4"], env=env, capture_output=True, text=True, errors="replace", cwd="/")
    r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), dict(status="crash", rc=q.returncode))
    gzip.open(D / "logs" / f"{t}.log.gz", "wt").write(q.stdout + q.stderr); open(D / "runmps.jsonl", "a").write(json.dumps(dict(tag=t, tl=float(TL), result=r)) + "\n")
    print(t, *(r.get(k) for k in ("status", "time", "objective", "root_lp_value", "root_bound", "bound", "nodes")), flush=True)
