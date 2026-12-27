"""P58 で、腕の根の道筋が既定と分かれるかを数える (2026-12-26、FMjE)。
python3 rootdiv.py 作業木 腕名=SUBSTOP値[,腕名=値...] [種]
値 "-" は SUBSTOP なし (既定。腕名 def に使い、同じ既定をもう一度回す腕にも使える)。根だけを回す: ログに "TRSTAT: tree start" が出たら TERM で止める (木に入らずに解けたら、そのまま終わる)。
1T・300 秒・OPENBLAS_NUM_THREADS=1・ENOMOTO_MIP_LOG=1・ENOMOTO_T_MIP_SEED=種。ログは logs/<腕>_<問題>_s<種>.log.gz (git には入れない)。
済んだものは飛ばす。比べは cmp.py。"""
import gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[3]; WT = Path(sys.argv[1])
ARMS = [a.split("=", 1) for a in sys.argv[2].split(",")]; SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
P = [p for p, s, th in json.load(open(D.parent / "p58_FMjE/pairs_p58_t1.json"))["pairs"]]
L = D / "logs"; L.mkdir(exist_ok=True)
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(SEED), ENOMOTO_MIP_THREADS="1")
for i, p in enumerate(P):
    for a, v in (ARMS if i % 2 == 0 else ARMS[::-1]):
        f = L / f"{a}_{p}_s{SEED}.log.gz"
        if f.exists(): continue
        mps = rb.fetch(p, MAIN / ".miplib_cache"); env = dict(env0)
        if v != "-": env["ENOMOTO_MIP_SUBSTOP"] = v
        t0 = time.time()
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
        out = []; cut = False
        for l in pr.stderr:
            out.append(l)
            if l.startswith("TRSTAT: tree start"):
                cut = True; pr.send_signal(signal.SIGTERM); break
        try: pr.wait(timeout=60)
        except subprocess.TimeoutExpired: pr.terminate(); pr.wait()
        with gzip.open(f, "wt") as g: g.write("".join(out))
        print(a, p, "木の手前で止め" if cut else "根で終わり", round(time.time() - t0, 1), flush=True)
print("全部済み", flush=True)
