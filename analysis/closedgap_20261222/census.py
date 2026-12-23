"""P58 の各問題で、前処理の後の目的値の刻み (と OBJINT の格子) を数える (closedgap、2026-12-22)。リポジトリの根から:
    python3 analysis/closedgap_20261222/census.py > analysis/closedgap_20261222/census.txt
作業木 ../es_cg (331c8294c) の .so で、1T・時間上限 5 秒・ENOMOTO_MIP_LOG=1 で解き、標準エラーの
`objective step with implied integers` と `OBJINT l: lattice` の行だけ拾う (刻みは根の前に出る)。"""
import os, re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = [l.strip() for l in open(ROOT / "analysis/rowsymh_20261210/p58.txt") if l.strip()]
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(PYTHONPATH=str(ROOT.parent / "es_cg/python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
for p in P:
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    code = ("import sys;sys.path.insert(0,%r);import run_miplib_benchmark as rb;from enomoto_solver import benchmark_highs as bh;"
            "m,_,_,_=rb._read_our_model_compat(bh,__import__('pathlib').Path(%r));m.solve(None,False,5.0,None,None,1,log=True)") % (str(ROOT / "scripts"), str(mps))
    r = subprocess.run([sys.executable, "-c", code], cwd="/", env=env, capture_output=True, text=True, timeout=300)
    st = [m.group(1) for m in re.finditer(r"objective step with implied integers: (\S+)", r.stderr)]
    la = [m.group(1) for m in re.finditer(r"OBJINT l: lattice (Some\(\([^)]*\)\)|None)", r.stderr)]
    print(p, "steps", st[:4], "lattice", la[:4], flush=True)
