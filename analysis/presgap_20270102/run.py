"""元の問題と書き換えた MPS を今の既定で交互に走らせる (src は変えない): python3 run.py <秒> <種,種,...> 札=MPS ... → run.jsonl と logs/。4T、直列、相対ギャップ 1e-4。
札は「問題:形」。計測中の印 (<git dir>/measuring) を置く。
環境変数 PG_ENV = {"形": {"名前": "値"}} の JSON で、形ごとに切り替えを足す (走の記録の env に残る)。PG_PY = 拡張の置き場所 (なければ python/)。"""
import atexit, gzip, json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; TL = sys.argv[1]; (D / "logs").mkdir(exist_ok=True)
MK = Path(subprocess.run(["git", "-C", str(D), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MK.write_text(f"pid {os.getpid()}\nwhat presgap run\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
V = subprocess.run(["git", "-C", str(D), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=os.environ.get("PG_PY", str(W / "python")), ENOMOTO_MIP_LOG="1")
X = json.loads(os.environ.get("PG_ENV", "{}"))
for s in sys.argv[2].split(","):
    for a in sys.argv[3:]:
        t, f = a.split("=", 1)
        q = subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", str(Path(f).resolve()), TL, "4", "1e-4"], env=env | dict(ENOMOTO_T_MIP_SEED=s) | X.get(t.split(":")[-1], {}), capture_output=True, text=True, errors="replace", cwd="/")
        r = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), dict(status="crash", rc=q.returncode, err=q.stderr[-300:]))
        lp = next((l.strip() for l in q.stderr.splitlines() if "root LP" in l), None)
        gzip.open(D / "logs" / f"{t.replace(':', '_')}_s{s}.log.gz", "wt").write(q.stdout + q.stderr)
        open(D / "run.jsonl", "a").write(json.dumps(dict(tag=t, seed=int(s), tl=float(TL), ver=V, env=X.get(t.split(":")[-1], {}), rootlp=lp, result=r)) + "\n"); print(t, s, r, lp, flush=True)
