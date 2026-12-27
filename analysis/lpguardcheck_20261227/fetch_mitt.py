"""Mittelmann の LP (scripts/run_mittelmann_benchmark.py の表) のうち、非零が 800 万以下のものを .mittelmann_cache/mps に展開して置く"""
import shutil, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts"))
import run_mittelmann_benchmark as M
C = R / ".mittelmann_cache"
for n, rel, rows, cols, nz in M.PROBLEMS:
    o = C / "mps" / f"{n}.mps"
    if nz > 8e6 or rows > 1.2e6 or n == "Primal2_1000" or o.exists(): continue
    try:
        raw = M.ensure_raw(C, n, rel)
        with tempfile.TemporaryDirectory(dir=C) as d: shutil.move(M.materialize_mps(C, rel, raw, Path(d)), o)
        print(n, o.stat().st_size, flush=True)
    except Exception as e: print(n, "失敗", e, flush=True)
