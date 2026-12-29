"""前処理が「向かい合う 2 行」を等式 1 本にまとめた数 (木を始めるまで) を版・札ごとに数える: python3 pairs.py 作業の置き場 一覧 名前=版[,札=値...] ...
2 本ずつ並べて走らせる。前処理が終わったら止める (解かない)。"""
import os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
S, lst, *arms = sys.argv[1:]; R = "/home/user/enomoto_solver"; arms = [a.split("=", 1) for a in arms]; names = sorted(set(open(lst).read().split()))
def one(na):
    n, (k, a) = na; v, *kv = a.split(","); e = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/{v}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_DEBUG_PRESOLVE_ROUNDS="1", ENOMOTO_MIP_LOG="1", **dict(x.split("=") for x in kv))
    p = subprocess.Popen([sys.executable, "-u", R + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{S}/miplib/{n}.mps", "--time-limit", "60", "--threads", "1"], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/"); c = 0; end = "終わらず"
    for l in p.stdout:
        q = re.match(r"PRESOLVE_OPPOSITE_PAIRS .*pairs=(\d+)", l); c += int(q[1]) if q else 0
        if l.startswith("MIP: SHRINK presolve end"): end = re.search(r"free columns \d+ of \d+", l)[0]; break
    p.kill(); p.wait(); return n, k, c, end
with ThreadPoolExecutor(2) as ex: D = {(n, k): (c, e) for n, k, c, e in ex.map(one, [(n, a) for n in names for a in arms])}
for n in names:
    if len({D[n, k] for k, _ in arms}) > 1 or any(D[n, k][0] for k, _ in arms): print(n, *[f"{k}: {D[n, k][0]} {D[n, k][1]}" for k, _ in arms], sep=" | ")
print("計", {k: sum(D[n, k][0] for n in names) for k, _ in arms}, "終わらず", [x for x, v in D.items() if v[1] == "終わらず"])
