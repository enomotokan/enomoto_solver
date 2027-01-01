"""元の問題での点の照合: python3 point0.py 版の場所 解の置き場 並列 → point0.txt。解のある全部の問題で、読んだままの問題に CONGFIX の規則だけをかけ、既知の解が締めた境界を破らないか (`ENOMOTO_MIP_CONGFIX_CHECK_INPUT`)。"""
import os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; pkg, sol, par = sys.argv[1:4]; F = sorted(Path(sol).resolve().glob("*.txt")); F = [f for f in F if f.stem != "info" and (W / ".miplib_cache" / f"{f.stem}.mps").exists()]
# 標準エラーを中継する台本 (run_miplib_benchmark.py の worker) を通すと、終わりの行が切れるので直に呼ぶ
RUN = "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as r; from enomoto_solver import benchmark_highs as bh; r._read_our_model_compat(bh, Path(sys.argv[2]))[0].solve(None, False, 60.0, None, None, 1)"
def one(f):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=pkg, ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_CONGFIX="1", ENOMOTO_MIP_CONGFIX_CHECK_INPUT=str(f))
    q = subprocess.run([sys.executable, "-c", RUN, str(W / "scripts"), str(W / ".miplib_cache" / f"{f.stem}.mps")], env=env, capture_output=True, text=True, errors="replace", cwd="/")
    m = re.search(r"CONGFIX_INPUT: (.*)", q.stderr + q.stdout); return f.stem, m[1] if m else f"出力なし rc {q.returncode}"
with ThreadPoolExecutor(int(par)) as ex: R = list(ex.map(one, F))
(D / "point0.txt").write_text("\n".join(f"{p} {t}" for p, t in R) + "\n")
N = [(p, t) for p, t in R if "同じ true" in t]; H = [(p, t) for p, t in N if not re.search(r"固定 0 締め 0 等式 0 実行不能 false", t)]
print("問題", len(R), "列が同じ", len(N), "点が実行可能", sum("実行可能 true" in t for _, t in N), "締まった", len(H)); print("締め", sum(int(re.search(r"固定 (\d+)", t)[1]) + int(re.search(r"締め (\d+)", t)[1]) for _, t in N))
print("破る・実行不能:", [(p, t) for p, t in N if not re.search(r"実行不能 false 破る 0 0 ", t)]); print("照らせず:", [(p, t) for p, t in R if (p, t) not in N])
