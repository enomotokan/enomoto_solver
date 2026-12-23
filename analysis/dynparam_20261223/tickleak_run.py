"""手間の数え漏れの調べ (HEAD5 の依頼 2026-12-23、Fnaw): 既存の診断 ENOMOTO_MIP_WORKCOUNT_DIAG=1 (区切りごとのスレッド CPU と手間) と
ENOMOTO_MIP_SUBMIP_VERBOSE=1 を付けて 1T で解き、標準エラーを tickleak_logs/<問題>_s<種>.log.gz に残す (行頭に始めからの秒)。
python3 tickleak_run.py <作業木> <秒> <問題,...> [種]。解き方は変えない (診断の出力だけ)。OPENBLAS_NUM_THREADS=1。"""
import gzip, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path(sys.argv[1]); TL = sys.argv[2]; PROBS = sys.argv[3].split(","); SEED = sys.argv[4] if len(sys.argv) > 4 else "1"
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CACHE = Path("/home/user/es_coll/.miplib_cache") if Path("/home/user/es_coll/.miplib_cache").is_dir() else D.parents[1] / ".miplib_cache"
L = D / "tickleak_logs"; L.mkdir(exist_ok=True)
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=SEED, ENOMOTO_MIP_WORKCOUNT_DIAG="1", ENOMOTO_MIP_SUBMIP_VERBOSE="1", PYTHONPATH=str(WT / "python"))
for p in PROBS:
    out = L / f"{p}_s{SEED}.log.gz"
    if out.exists(): continue
    mps = rb.fetch(p, CACHE); t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd="/")
    with gzip.open(str(out) + ".part", "wt") as f:
        for l in pr.stderr: f.write(f"[{time.time() - t0:8.2f}] {l}")
        f.write(pr.stdout.read())
    pr.wait(); os.rename(str(out) + ".part", out)
    print(p, round(time.time() - t0, 1), flush=True)
