"""fuzz 一式 (scripts/mip_fuzz_*.py) を環境変数なし (既定) で: fuzzall.py スレッド 件数 → 1 行ずつ"""
import glob, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
th, N = sys.argv[1:3]
def run(f):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH="/home/user/es_pen/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=th, FUZZ_THREADS=th, ENOMOTO_MIP_REL_GAP="1e-9")
    t = time.time()
    try: r = subprocess.run([sys.executable, f, N], env=e, capture_output=True, text=True, timeout=900, cwd="/", errors="replace"); o, c = r.stdout.strip().splitlines(), r.returncode
    except subprocess.TimeoutExpired as x: o, c = [(x.stdout or b"").decode()[-200:]], "時間切れ"
    return f"{os.path.basename(f)} rc={c} {time.time()-t:.0f}s | " + " / ".join(l[:200] for l in o[-2:])
with ThreadPoolExecutor(4 if th == "1" else 1) as ex:
    for l in ex.map(run, sorted(glob.glob("/home/user/enomoto_solver/scripts/mip_fuzz_*.py"))): print(l, flush=True)
