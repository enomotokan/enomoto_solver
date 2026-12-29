"""切のとき道筋が同じかの確かめ: python3 offchk.py 前の版の作業木 問題...  両方の版を環境変数なし・1T・種 1 で回し、状態・目的・下界・ノード数を並べる"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; ng = 0
for n in sys.argv[2:]:
    R = []
    for w in (sys.argv[1], str(WT)):
        env = dict(os.environ, PYTHONPATH=w + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1")
        q = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(WT / ".miplib_cache" / f"{n}.mps"), "120", "1", "1e-4"], cwd="/", env=env, capture_output=True, text=True)
        r = json.loads(q.stdout.splitlines()[-1]); R.append((r["status"], r["objective"], r["bound"], r["nodes"], round(r["time"], 1)))
    ok = R[0][:4] == R[1][:4]; ng += not ok; print("同じ" if ok else "違う", n, *R, flush=True)
print("違い", ng)
