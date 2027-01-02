"""元の問題と書き換えた MPS を今の既定で交互に走らせる (src は変えない): python3 run.py <秒> <種,種,...> 札=MPS ... → run.jsonl と logs/。環境変数 TH のスレッド (既定 4)、直列、相対ギャップ 1e-4。
札は「問題:形」。計測中の印 (<git dir>/measuring) を置く。"""
import atexit, gzip, json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; TL = sys.argv[1]; (D / "logs").mkdir(exist_ok=True)
MK = Path(subprocess.run(["git", "-C", str(D), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MK.write_text(f"pid {os.getpid()}\nwhat formup_a run\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
V = subprocess.run(["git", "-C", str(D), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_LOG="1")
for s in sys.argv[2].split(","):
    for a in sys.argv[3:]:
        t, f = a.split("=", 1)
        q = subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", str(Path(f).resolve()), TL, os.environ.get("TH", "4"), "1e-4"], env=env | dict(ENOMOTO_T_MIP_SEED=s), capture_output=True, text=True, errors="replace", cwd="/")
        r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), dict(status="crash", rc=q.returncode, err=q.stderr[-300:]))
        lp = next((l.strip() for l in q.stderr.splitlines() if "root LP" in l), None)
        gzip.open(D / "logs" / (t.replace(":", "_") + "_s" + s + ("_t" + os.environ["TH"] if "TH" in os.environ else "") + ".log.gz"), "wt").write(q.stdout + q.stderr)
        open(D / "run.jsonl", "a").write(json.dumps(dict(tag=t, th=int(os.environ.get("TH", "4")), seed=int(s), tl=float(TL), ver=V, rootlp=lp, result=r)) + "\n"); print(t, s, r, lp, flush=True)
