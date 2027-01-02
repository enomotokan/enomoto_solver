"""前処理後の問題を書き出す: python3 dump.py <置く所> <並列> <1 問の上限秒> [名前=値 ...] → <置く所>/<問題>.mps と dump.jsonl。再開できる。COMPSPLIT=0 (成分に分ける道は書き出さないので)。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; O = Path(sys.argv[1]); O.mkdir(parents=True, exist_ok=True); N, T = int(sys.argv[2]), float(sys.argv[3])
ps = json.load(open(W / "analysis/structheur_20261218/probs.json"))["all"] + json.load(open(D / "hold100.json"))["sel"]; C = W / ".miplib_cache"
ps.sort(key=lambda p: (C / f"{p}.mps").stat().st_size)
done = {json.loads(l)["p"] for l in open(O / "dump.jsonl")} if (O / "dump.jsonl").exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_COMPSPLIT="0", ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1", **dict(a.split("=", 1) for a in sys.argv[4:]))
def go(p):
    if p in done: return
    f = O / f"{p}.mps"; e = dict(env, ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(f)); t = time.time()
    try: r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(C / f"{p}.mps"), "--time-limit", str(T), "--threads", "1"], env=e, cwd="/", capture_output=True, text=True, timeout=T + 30); err, out = r.stderr, r.stdout
    except subprocess.TimeoutExpired as x: err, out = (x.stderr or b"").decode(errors="replace"), ""
    m = re.search(r"presolve finished in ([\d.]+)s \(before the dump, offset (\S+)\)", err); js = [l for l in out.splitlines() if l.startswith("{")]
    keep = [l[:300] for l in err.splitlines() if re.search(r"(LIFTSPP|DUALAGG|VBLIFT|PAIRROW|IBAGG|VUBAGG|INTPROBE|CONGFIX|HNFPRE|CLRSYM|VALLINK|MTZ|EQACT|DUALEQ|ROWDOM|FOLD|OBJUB|FMELIM|COMPSPLIT|enumerat)", l)][:60]
    open(O / "dump.jsonl", "a").write(json.dumps(dict(p=p, ok=f.exists() and m is not None, pre=float(m[1]) if m else None, off=float(m[2]) if m else None, res=json.loads(js[-1]) if js else None, sec=round(time.time() - t, 1), log=keep)) + "\n")
with ThreadPoolExecutor(N) as ex: list(ex.map(go, ps))
