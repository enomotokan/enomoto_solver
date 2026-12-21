"""neos-911970 の 1T 種 1 を、ログつき (Model.solve の log=True) で解いて stderr を logs911/<腕>.log に残す (HEAD5 2026-12-21)。
    python3 analysis/v031cmp_20261221/n911/log911.py 腕 [腕 ...]   (腕は run911.py の名前か tr_<文字>)
解き方は run911.py と同じ作業木・環境に、詳しい出力 ENOMOTO_MIP_LOG=1 を足す (終わりの TREEROWS・プールの伝播の数はこれでしか出ない)。"""
import os, sys, subprocess
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[2]
sys.argv_save = sys.argv[1:]
sys.argv = [sys.argv[0]]
import importlib.util
spec = importlib.util.spec_from_file_location("r", D / "run911.py")
src = (D / "run911.py").read_text().split("\ndone = set()")[0]  # 腕と環境の定義だけ読む
g = {"__file__": str(D / "run911.py")}
exec(compile(src, "run911.py", "exec"), g)
ARMS = dict(g["ARMS"]); ARMS.update({f"tr_{v}": {"ENOMOTO_MIP_TREEROWS": v} for v in ("a", "b", "bc", "ab")})
g["ARMS"].update(ARMS)
mps = g["rb"].fetch(g["P"], ROOT / ".miplib_cache")
(D / "logs911").mkdir(exist_ok=True)
code = ("import sys,time,json;sys.path.insert(0,%r);import run_miplib_benchmark as rb;from enomoto_solver import benchmark_highs as bh;"
        "m,_,_,_=rb._read_our_model_compat(bh,__import__('pathlib').Path(%r));t=time.perf_counter();r=m.solve(None,True,600.0,None,None,1);"
        "print(json.dumps({'status':r['status'],'objective':r['objective'],'nodes':r['nodes'],'time':time.perf_counter()-t}))") % (str(ROOT / "scripts"), str(mps))
for arm in sys.argv_save:
    with open(D / "logs911" / f"{arm}.log", "w") as ef:
        p = subprocess.run([sys.executable, "-c", code], cwd="/", env=dict(g["env_for"](arm, 1, 1), ENOMOTO_MIP_LOG="1"), stdout=subprocess.PIPE, stderr=ef, text=True, timeout=900)
    print(arm, p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.returncode, flush=True)
