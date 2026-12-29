"""足切りの見分けの走 (直列): python3 sel.py 出力.jsonl スレッド 制限秒 種,種 問題...
既定 D と足切りなし Sr を続けて回す (順は種と問題で入れ替える)。解く時間と、最初の根のループのラウンドごとの記録 (root.py と同じ並び) を残す。続きから回る。
計測中の印 <git dir>/measuring を置く。"""
import atexit, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; SRC = Path(os.environ.get("CS_WT", WT.parent / "es_cs"))
ARMS = {"D": {}, "Sr": {"ENOMOTO_T_CUTSEL_MIN_REL": "0"}}
out, th, tl, seeds, *names = sys.argv[1:]
M = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
if M.exists() and os.path.exists("/proc/" + M.read_text().split()[1]): sys.exit("ほかの計測中")
M.write_text(f"pid {os.getpid()}\nwhat cutstall sel\n"); atexit.register(lambda: M.unlink(missing_ok=True))
done = {(r["p"], r["arm"], r["seed"], r["th"], r["tl"]) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
for sd in seeds.split(","):
    for i, p in enumerate(names):
        for arm in sorted(ARMS, reverse=(i + int(sd)) % 2 == 1):
            if (p, arm, sd, th, tl) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(SRC / "python"), ENOMOTO_T_MIP_SEED=sd, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CUTSTOP_LOG="1", **ARMS[arm]); t0 = time.time(); loops, cur, res, probe = [], [], {}, []
            with subprocess.Popen([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(WT / ".miplib_cache" / f"{p}.mps"), tl, th, "1e-4"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace") as pr:
                for s in pr.stdout:
                    if s.startswith("CUTTK round "):
                        m = re.match(r"CUTTK round (\d+) obj (\S+) tk (\d+) rows (\d+) nnz (\d+) total_tk (\d+) secs (\S+)", s)
                        if m: cur.append([int(m[1]), float(m[2]), int(m[3]), int(m[4]), int(m[6]), float(m[7])])
                    elif s.startswith("CUTFRAC round ") and cur: f = s.split(); cur[-1] += [int(f[6]), float(f[8])]
                    elif s.startswith("CUTSTOP {"): loops.append(dict(stop=json.loads(s[8:]), rounds=cur)); cur = []
                    elif s.startswith("MIP: cut selection probe"): probe.append(s.strip()[:300])
                    elif s.startswith("{"): res = json.loads(s)
                rc = pr.wait()
            r = dict(p=p, arm=arm, seed=sd, th=th, tl=tl, rc=rc, status=res.get("status"), time=res.get("time"), obj=res.get("objective"), bound=res.get("bound"), nodes=res.get("nodes"), probe=probe, loops=loops, wall=round(time.time() - t0, 1), at=time.strftime("%m-%d %H:%M:%S"))
            open(out, "a").write(json.dumps(r) + "\n"); print(r["at"], p, arm, sd, r["status"], r["time"] and round(r["time"], 1), r["nodes"], flush=True)
print("all done")
