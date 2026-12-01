"""段階 1 (数えるだけ): python count.py 並べる数 [--env 名前=値 ...] [--tag 行の印] [--out 出力] → diag.jsonl。
既定は --env ENOMOTO_MIP_MCF_REPAIR_DIAG=x --tag "MCF REPAIR DIAG" --out diag.jsonl。ほかの診断 (例: H7if の隠れた網) も env と印を替えて同じ形で数えられる。
P の 58 問 (analysis/cbcimpl_20261029/probs.py) と MIPLIB 2017 の 240 問 (analysis/cut1t_20261129/problems.json) を、
ENOMOTO_MIP_MCF_REPAIR_DIAG=x (前処理の後の問題で網の検出と、欠けた節点の行を補った検出をして終える) で 1 スレッドで解き、
`MCF REPAIR DIAG` の行を集める。既にある問題は飛ばす。1 問 600 秒で打ち切る (前処理が終わらない問題)。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
R = D.parents[1]
sys.path.insert(0, str(R / "analysis/cbcimpl_20261029"))
from probs import PROBS as P58  # noqa: E402
ALL = json.loads((R / "analysis/cut1t_20261129/problems.json").read_text())["all"]
PROBS = list(dict.fromkeys(list(P58) + ALL))
import argparse
ap = argparse.ArgumentParser()
ap.add_argument("nj", type=int, nargs="?", default=1)
ap.add_argument("--env", action="append", default=None)
ap.add_argument("--tag", default="MCF REPAIR DIAG")
ap.add_argument("--out", default="diag.jsonl")
A = ap.parse_args()
ENV = dict(kv.split("=", 1) for kv in (A.env or ["ENOMOTO_MIP_MCF_REPAIR_DIAG=x"]))
TAG = A.tag
OUT = D / A.out
CODE = """
import sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
_, lp = bh._load_lp(Path(sys.argv[1]))
m, _, _ = bh._build_our_model(lp)
m.solve(None, False, 600, None, None, 1, True)
"""
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENV); env["ENOMOTO_MIP_THREADS"] = "1"
    f = R / ".miplib_cache" / f"{p}.mps"
    if not f.exists():
        return {"problem": p, "diag": None, "note": "no file"}
    try:
        o = subprocess.run([sys.executable, "-c", CODE, str(f)], env=env, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600).stdout.decode(errors="replace")
    except subprocess.TimeoutExpired:
        return {"problem": p, "diag": None, "note": "timeout"}
    l = [x for x in o.splitlines() if TAG in x]
    note = "" if l else ("solved in presolve" if "optimal" in o.lower() or "infeasible" in o.lower() else "no line")
    return {"problem": p, "p58": p in P58, "diag": l[-1].split(TAG + ": ", 1)[1] if l else None, "note": note}
if __name__ == "__main__":
    nj = A.nj
    done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
    todo = [p for p in PROBS if p not in done]
    print(f"{len(PROBS)} 問、残り {len(todo)}", flush=True)
    with ThreadPoolExecutor(nj) as ex:
        for r in ex.map(one, todo):
            with open(OUT, "a") as f:
                f.write(json.dumps(r) + "\n")
            print(r["problem"], (r["diag"] or r["note"])[:160], flush=True)
