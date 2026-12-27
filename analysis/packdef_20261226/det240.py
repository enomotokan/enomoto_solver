"""benchmark 240 問 (と手元の問題・自作の箱詰め) で、詰め込みの形の検出だけを前処理の後に回す (1T、前処理の上限 600 秒)。
PKG=<enomoto_solver/ の置き場> python3 det240.py det240.jsonl <並列> [bp|置き場]。続きから回る。cnt = ENOMOTO_MIP_PACKCNT の値"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; OUT = Path(sys.argv[1]); LK = threading.Lock()
if sys.argv[3:] == ["bp"]: P = [(f"bp{i:02d}", f"/home/user/bp_mps/bp{i:02d}.mps") for i in range(60)]
elif sys.argv[3:]: P = [(f.stem, str(f)) for f in sorted(Path(sys.argv[3]).glob("*.mps"))]  # 置き場の中の全部 (並べ替えの確かめ)
else:
    A = json.load(open(D.parent / "rel240f_20261223/problems.json"))["all"]; P = [(p, f"/home/user/mps_bench/{p}.mps") for p in A]
    P += [(f.stem, str(f)) for f in sorted((R / ".miplib_cache").glob("*.mps")) if f.stem not in set(A)]
    P.sort(key=lambda x: os.path.getsize(x[1]) if os.path.exists(x[1]) else 0)
done = {(r["problem"], r["cnt"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def run(j):
    (p, f), c = j
    if (p, c) in done or not os.path.exists(f): return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=os.environ["PKG"], ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_PACKCNT=str(c), ENOMOTO_MIP_BINPACK_DETECT_ONLY="1", ENOMOTO_T_MIP_SEED="1")
    t = time.time(); m = e = None
    for _ in range(6):  # ほかの行と混ざって読めない回があるので、読めるまで
        try: e = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", f, "--time-limit", "600", "--threads", "1"], env=env, capture_output=True, timeout=1300, cwd="/")
        except subprocess.TimeoutExpired: break
        m = re.search(r"BINPACK_DETECT: (.*?\), .*?|.*?)\((knap.*?s)\)", e.stderr.decode(errors="replace"))
        if m or time.time() - t > 200: break
    r = dict(problem=p, cnt=c, det=m[1].strip() if m else None, sec=round(time.time() - t, 1))
    if not m: r["tail"] = e.stderr.decode(errors="replace")[-200:] if e else "timeout"
    with LK, open(OUT, "a") as g: g.write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(int(sys.argv[2])) as ex: list(ex.map(run, [(x, c) for x in P for c in (0, 1)]))
print("DETDONE")
