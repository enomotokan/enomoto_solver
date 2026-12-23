"""submipdiff 段 1b: 段 1 の当方だけを、成果連動の打ち切りなし (ENOMOTO_MIP_NO_SUBMIP_OUTCOME_STOP=1) で 150 秒。結果 res1b.jsonl、ログ logs1b/。
元の説明 (段 1): 外側の求解を 1T・種 1・600 秒で 1 本ずつ回し、根のサブ MIP を書き出す。python3 run1.py 問題,...
- ours: 作業木 /home/user/es_x の python/ (版は res に残す)。ENOMOTO_MIP_LOG=1、ENOMOTO_MIP_SUBMIP_DUMP で根のサブ MIP を MPS に書く。
- highs: 計測用の 1.16.1 (subdiag.patch、道筋は変えない)。HIGHS_SUBMIP_DUMP で外側の全部のサブ MIP を MPS に書き、SUBDIAG の行を出す。
MPS は SUBMIPDIFF_WORK (コミットしない) の下。結果 res1.jsonl、ログ logs1/。計測中の印を置く。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]; W = Path(os.environ["SUBMIPDIFF_WORK"])
WT = Path("/home/user/es_x"); HB = W / "hsrc/build/bin/highs"; TL = 150
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "res1b.jsonl"; LOGS = D / "logs1b"; LOGS.mkdir(exist_ok=True)
MARK = ROOT / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat submipdiff 段 1b\n")
atexit.register(lambda: MARK.unlink(missing_ok=True) if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") else None)
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
done = {(r["problem"], r["solver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith(("ENOMOTO_", "HIGHS_"))}; env0["OPENBLAS_NUM_THREADS"] = "1"
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
for p in sys.argv[1].split(","):
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    for s in ("ours",):
        if (p, s) in done: continue
        dd = W / "dump1b" / s / p; dd.mkdir(parents=True, exist_ok=True); env = dict(env0); t0 = time.time()
        if s == "ours":
            env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_NO_SUBMIP_OUTCOME_STOP="1", ENOMOTO_MIP_SUBMIP_DUMP=str(dd) + "/")
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"], env=env, capture_output=True, text=True, cwd="/", timeout=TL * 2)
            res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        else:
            env["HIGHS_SUBMIP_DUMP"] = str(dd) + "/"
            pr = subprocess.run([str(HB), str(mps), str(TL), "1"], env=env, capture_output=True, text=True, cwd=W, timeout=TL * 2)
            m = re.search(r"^RESULT status (.*) obj (\S+) bound (\S+) nodes (\d+) time (\S+)", pr.stdout, re.M)
            res = {"status": m[1], "objective": float(m[2]), "bound": float(m[3]), "nodes": int(m[4]), "time": float(m[5])} if m else {"status": "crash", "rc": pr.returncode}
        with gzip.open(LOGS / f"{p}_{s}.log.gz", "wt") as f: f.write(pr.stdout + "\n" + pr.stderr)
        rec = {"problem": p, "solver": s, "src": SRC if s == "ours" else "1.16.1+subdiag", "tl": TL, "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
        with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
        print(p, s, res.get("status"), res.get("objective"), res.get("time"), res.get("nodes"), flush=True)
