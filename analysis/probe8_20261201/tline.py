"""前処理の段階の時刻を取る: python tline.py 問題 出力 [環境変数=値 ...]。
当方を 4 スレッド・種 1・ENOMOTO_MIP_LOG=1 で解き、ログの各行に始めからの経過秒をつけて出力に書く (ほかの ENOMOTO_ は外す)。"""
import os, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]
p, out = sys.argv[1], sys.argv[2]
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(ENOMOTO_MIP_THREADS=os.environ.get("TH", "4"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
env.update(dict(a.split("=", 1) for a in sys.argv[3:]))
CODE = """
import sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
_, lp = bh._load_lp(Path(sys.argv[1]))
m, _, _ = bh._build_our_model(lp)
print("@@LOADED", flush=True)
r = m.solve(None, False, float(sys.argv[2]), None, None, 4, True)
"""
t0 = time.time()
pr = subprocess.Popen([sys.executable, "-u", "-c", CODE, str(R / ".miplib_cache" / f"{p}.mps"), os.environ.get("TL", "600")], env=env, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
tl = None
with open(out, "w") as f:
    for line in pr.stdout:
        t = time.time() - t0
        if line.startswith("@@LOADED"):
            tl = t
        f.write(f"{t:8.3f} {'' if tl is None else f'{t - tl:8.3f}'} {line}")
pr.wait()
print("total", round(time.time() - t0, 2), "after load", round(time.time() - t0 - (tl or 0), 2))
