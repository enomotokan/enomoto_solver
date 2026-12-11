"""cygnet: 前処理の後の問題を成分に分けたもの (split.py) と、分けない元の問題を、今の既定で解いて比べる。

使い方: python run_cyg.py 作業ディレクトリ 名前:MPS:スレッド数:秒[:環境変数=値,...] ...
結果は 作業ディレクトリ/res.jsonl に 1 行ずつ追記し、ログ (log=True) は 作業ディレクトリ/<名前>.log に書く。済んだ名前は飛ばす。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
WORKER = r"""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
from run_miplib_benchmark import _read_our_model_compat
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = _read_our_model_compat(bh, Path(sys.argv[2]))
t = time.perf_counter()
r = m.solve(None, False, float(sys.argv[4]), None, None, int(sys.argv[3]), True)
t = time.perf_counter() - t
print("RESULT " + json.dumps({k: r.get(k) for k in ("status", "objective", "best_bound", "nodes", "root_bound", "first_solution_time", "first_solution_objective")} | {"time": t}), flush=True)
"""


def main():
    wd = Path(sys.argv[1])
    out = wd / "res.jsonl"
    done = {json.loads(l)["name"] for l in out.read_text().splitlines()} if out.exists() else set()
    for spec in sys.argv[2:]:
        name, mps, th, tl, *extra = spec.split(":")
        if name in done:
            continue
        env = dict(os.environ, ENOMOTO_T_MIP_SEED="1")
        for kv in (extra[0].split(",") if extra and extra[0] else []):
            k, v = kv.split("=", 1)
            env[k] = v
        w = time.time()
        p = subprocess.run([sys.executable, "-c", WORKER, str(REPO), mps, th, tl], env=env, capture_output=True, text=True)
        (wd / f"{name}.log").write_text(p.stdout + p.stderr)
        res = next((json.loads(l[7:]) for l in p.stdout.splitlines() if l.startswith("RESULT ")), None)
        row = {"name": name, "mps": mps, "threads": int(th), "tl": float(tl), "result": res, "env": extra[0] if extra else "", "wall": round(time.time() - w, 1), "rc": p.returncode}
        with out.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(name, res and (res["status"], res["objective"], res["best_bound"], round(res["time"], 1), res["nodes"]), flush=True)


if __name__ == "__main__":
    main()
