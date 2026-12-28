"""切れた組の段ごとの診断: python wit.py <版> <作業場所> <問題> <種> <REORDER> <出力>。最適解を並べ替えた列の順に ENOMOTO_DEBUG_PRESOLVE_WITNESS=@ファイル で渡し、stderr を出力に残す (EXTRA も効く)"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
M = Path(__file__).resolve().parents[2]; ver, W, p, seed, reo, out = sys.argv[1], Path(sys.argv[2]), *sys.argv[3:7]
ns = {"__file__": __file__}; exec(open(Path(__file__).with_name("check.py")).read().split("with tempfile.TemporaryDirectory")[0], ns)
with tempfile.TemporaryDirectory(dir=W) as t:
    src = M / f".miplib_cache/{p}.mps"
    if int(seed): q = f"{t}/{p}.mps"; subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(src), q, seed], check=True); src = q
    x = [ns["S"]["x"].get(k, 0.0) for k in ns["names"](src)]; w = f"{t}/w.txt"; open(w, "w").write(",".join(map(repr, map(float, x))))
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=ver, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_REORDER=reo, ENOMOTO_DEBUG_PRESOLVE_WITNESS="@" + w,
               ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=f"{t}/pre.mps", ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="2")
    env.update(a.split("=", 1) for a in os.environ.get("EXTRA", "").split(",") if a)
    with open(out, "w") as e: subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(src), "--time-limit", "120", "--threads", "1"], env=env, stdout=subprocess.DEVNULL, stderr=e, cwd="/")
