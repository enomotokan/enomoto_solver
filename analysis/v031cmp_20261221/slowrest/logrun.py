"""slowrest の手順 3: 1 本をログつき (ハーネスと同じ引数に log=True、ENOMOTO_MIP_LOG=1) で解き、stderr を slowrest/logs/<名>.log に残す。
    python3 analysis/v031cmp_20261221/slowrest/logrun.py 名 版 問題 T 種 [変数=値 ...]
      版は v031・tip・diag (7c76a0406)・diag2 (90abb6666、CUTSEL_PROBE の c の診断つき) のどれか。例: logrun.py eil1_tip_s4 tip eil33-2 1 4
                                             logrun.py eil1_clq0_s4 tip eil33-2 1 4 ENOMOTO_MIP_CLQTAB=0
解き方・環境は run.py と同じ (ENOMOTO_ を外して種・スレッド・腕の変数だけ置く、OPENBLAS_NUM_THREADS=1、600 秒。環境変数 LOGRUN_TL で秒を変える)。版 new は ../es_new (1dc648df2)、main はこのリポジトリ。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
WT = {"v031": ROOT.parent / "es_v031", "tip": ROOT.parent / "es_tip", "diag": ROOT.parent / "es_diag", "diag2": ROOT.parent / "es_diag2", "new": ROOT.parent / "es_new", "main": ROOT}
name, ver, prob, th, seed = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
extra = dict(a.split("=", 1) for a in sys.argv[6:])
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(PYTHONPATH=str(WT[ver] / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
if th > 1: env["ENOMOTO_MIP_THREADS"] = str(th)
env.update(extra)
mps = rb.fetch(prob, ROOT / ".miplib_cache")
(D / "logs").mkdir(exist_ok=True)
code = ("import sys,time,json;sys.path.insert(0,%r);import run_miplib_benchmark as rb;from enomoto_solver import benchmark_highs as bh;"
        "m,_,_,_=rb._read_our_model_compat(bh,__import__('pathlib').Path(%r));t=time.perf_counter();r=m.solve(None,False,%s,None,None,%d,log=True);"
        "print(json.dumps({'status':r['status'],'objective':r['objective'],'nodes':r['nodes'],'time':time.perf_counter()-t}))") % (str(ROOT / "scripts"), str(mps), os.environ.get("LOGRUN_TL", "600.0"), th)
with open(D / "logs" / f"{name}.log", "w") as ef:
    p = subprocess.run([sys.executable, "-c", code], cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=900)
print(name, p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.returncode, flush=True)
