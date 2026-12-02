"""共通部分のくくり出しの数え (analysis/factor_20261202): P の 58 問と 240 問 (重複を除いた 256 問、analysis/hidnet_20261201/count.py と同じ) で、
- ours: `ENOMOTO_MIP_FACTOR=cx` (前処理の後、ROWCLEAN の後で数えて止める) の `MIP: FACTOR:` の行。oursu は `cux` (収穫の逓減で止めない)
- cpsat: ortools 9.15.6755 の CP-SAT を `stop_after_presolve:true`・1 ワーカーで回し、`[FindBigVerticalLinearOverlap]`・
  `[FindBigHorizontalLinearOverlap]` の行 (前処理の回りごと)
を count_<ours|cpsat>.jsonl に 1 問 1 行で書く。
使い方 (リポジトリの根から): python analysis/factor_20261202/count.py <ours|oursu|cpsat> [同時の数、既定 2]。既にある問題は飛ばす。1 問 600 秒で打ち切る。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
ALL = list(dict.fromkeys(PROBS + json.load(open(WT / "analysis/cut1t_20261129/problems.json"))["all"]))
KIND = sys.argv[1]
NPAR = int(sys.argv[2]) if len(sys.argv) > 2 else 2
OUT = D / f"count_{KIND}.jsonl"
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
CP = """
import sys
from ortools.linear_solver.python import model_builder as mb
m = mb.Model()
if not m.import_from_mps_file(sys.argv[1]):
    print("IMPORT FAILED", file=sys.stderr); sys.exit(2)
s = mb.Solver("sat"); s.enable_output(True); s.set_time_limit_in_seconds(600)
s.set_solver_specific_parameters("num_workers:1 log_search_progress:true stop_after_presolve:true")
s.solve(m)
"""


def num(s):
    return int(s.replace("'", ""))


def one(p):
    mps = str(WT / ".miplib_cache" / f"{p}.mps")
    t0 = time.time()
    row = {"problem": p}
    try:
        if KIND in ("ours", "oursu"):
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_FACTOR": "cx" if KIND == "ours" else "cux"})
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", mps, "--time-limit", "600", "--threads", "1"],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=650)
            line = next((l for l in pr.stderr.splitlines() if l.startswith("MIP: FACTOR:")), None)
            row["line"] = line
            if line:
                m = re.search(r"(\d+) blocks \((\d+) integer\), (\d+) row parts, (\d+) columns, saved nnz (\d+) of (\d+) \(largest (\d+)x(\d+)\)", line)
                row.update(blocks=int(m[1]), intblocks=int(m[2]), saved=int(m[5]), nnz=int(m[6]), big=[int(m[7]), int(m[8])], stopped="stopped" in line, budget="diminishing" in line,
                           secs=float(re.findall(r"\(([\d.]+)s", line)[-1]))
            row["status"] = "ok" if line else "noline"
        else:
            pr = subprocess.run([sys.executable, "-c", CP, mps], cwd=WT, capture_output=True, text=True, timeout=650)
            out = pr.stdout + pr.stderr
            v = [(num(a), num(b)) for a, b in re.findall(r"\[FindBigVerticalLinearOverlap\] #blocks=([\d']+) #saved_nz=([\d']+)", out)]
            h = re.findall(r"\[FindBigHorizontalLinearOverlap\][^\n]*", out)
            row.update(vertical=v, horizontal=[x.split("]", 1)[1].strip() for x in h], saved=sum(b for _, b in v),
                       status="ok" if "IMPORT FAILED" not in out and pr.returncode == 0 else f"rc{pr.returncode}")
            if row["status"] != "ok":
                row["tail"] = out[-300:]
    except subprocess.TimeoutExpired:
        row["status"] = "timeout"
    row["wall"] = round(time.time() - t0, 1)
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, row["status"], row.get("saved"), row["wall"], flush=True)


with ThreadPoolExecutor(NPAR) as ex:
    list(ex.map(one, [p for p in ALL if p not in done]))
