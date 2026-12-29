"""前処理だけを 2 つの版で回し、run_extended の呼びごとの縮約の指紋 (PRESOLVE_HASH)・回りごとの行と列と作業量・ログの行が同じかを見る。
python3 hash.py <基準の作業木> <新しい作業木> <出力 jsonl> <並列> <スレッド> [問題ファイル]  (種 1、上限 600 秒、根の前で止める。続きから回る)
違いのほか、run_extended の秒の合計も控える (並列で回すので秒は目安)。"""
import hashlib, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
M = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
B, N, OUT, W, T = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
PF = Path(sys.argv[6]) if len(sys.argv) > 6 else Path(__file__).resolve().parent / "probs.txt"
TIME = re.compile(r"\d+\.\d+ ?m?s\b|secs [\d.]+|_secs [\d.]+|\bt=[\d.]+ms|(?:expected|time left) Some\([\d.e+-]+\)"); LK = threading.Lock()
done = {(r["p"], r["t"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
CODE = "import sys; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; bh._read_our_model(Path(sys.argv[1]))[0].solve(None, False, 600.0, 1e-4, None, int(sys.argv[2]))"
def one(V, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(V / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_DEBUG_PRESOLVE_HASH="1", ENOMOTO_DEBUG_PRESOLVE_ROUNDS="1")
    try: e = subprocess.run([sys.executable, "-c", CODE, str(mps), T], env=env, capture_output=True, text=True, errors="replace", cwd="/", timeout=700).stderr
    except subprocess.TimeoutExpired as x: e = (x.stderr or b"").decode(errors="replace")
    L = e.splitlines(); h = [l for l in L if l.startswith("PRESOLVE_HASH")]; rd = [TIME.sub("T", l) for l in L if l.startswith("PRESOLVE_ROUND")]
    lg = [TIME.sub("T", l) for l in L if l.startswith("MIP") and "memcap" not in l.lower()]
    return h, rd, lg, sum(float(m) for m in re.findall(r"PRESOLVE_ROUNDS_END.* t=([\d.]+)ms", e)) / 1e3
def run(p):
    if (p, T) in done: return
    try: mps = rb.fetch(p, M / ".miplib_cache")
    except Exception as x: print("fetch", p, x, flush=True); return
    a, b = one(B, mps), one(N, mps)
    dl = next(((i, x[:160], y[:160]) for i, (x, y) in enumerate(zip(a[2], b[2])) if x != y), None)
    r = dict(p=p, t=T, n=len(a[0]), rounds=len(a[1]), hash=a[0] == b[0], rnd=a[1] == b[1], log=a[2] == b[2], sb=round(a[3], 3), sn=round(b[3], 3), dl=dl)
    with LK: open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, r["n"], r["rounds"], r["hash"], r["rnd"], r["log"], r["sb"], r["sn"], flush=True)
with ThreadPoolExecutor(W) as ex: list(ex.map(run, PF.read_text().split()))
print("### 済み")
