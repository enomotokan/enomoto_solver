"""ノード数に上限を付けた版 (環境変数 AB_NL="問題:上限,..."、時間切れの問題の道筋の一致を見る)。元は datalayout_20261223/ab.py。
双対証明の並べ替えの比べ: 前の版 (base) と新しい版 (new) の 2 つの .so を同じ台で交互に回す (HEAD5 の依頼 2026-12-23)。
python3 ab.py <出力 jsonl> <スレッド> <秒> <問題,...> <種,...> [<回の並び 例 BNNB>]
- base は /home/user/es_dlbase/python、new は /home/user/es_dlnew/python (どちらも同じ版の本体で、new だけ src/mip/solver.rs の並べ替えが入る)。
- 1 回ごとに状態・目的値・下界・ノード・秒・根の値と、ログの最後の行 (外側の求解の `MIP: TICKS cpu`・最後の進みの行の lp_iters) を残す。
  道筋が同じなら、ノード・目的値・ticks の total (手間の数え) がすべて一致する。
- 1T は OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。済んだ回は飛ばす (再開できる)。"""
import atexit, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
OUT = Path(sys.argv[1]); TH = int(sys.argv[2]); TL = float(sys.argv[3]); PROBS = sys.argv[4].split(","); SEEDS = [int(x) for x in sys.argv[5].split(",")]
ORDER = sys.argv[6] if len(sys.argv) > 6 else "BNNB"
NL = dict(x.split(":") for x in os.environ["AB_NL"].split(","))
PY = {"B": "/home/user/es_dlbase/python", "N": "/home/user/es_dlnew/python"}
CACHE = Path("/home/user/es_coll/.miplib_cache") if Path("/home/user/es_coll/.miplib_cache").is_dir() else WT / ".miplib_cache"
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
MARK = WT / ".git" / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat datalayout ab {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
done = {(r["problem"], r["seed"], r["rep"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1")
for p in PROBS:
    mps = rb.fetch(p, CACHE)
    for seed in SEEDS:
        for rep, arm in enumerate(ORDER):
            if (p, seed, rep) in done: continue
            env = dict(env0, PYTHONPATH=PY[arm], ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_NODE_LIMIT=NL[p])
            t0 = time.time()
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(TH)],
                                env=env, capture_output=True, text=True, cwd="/")
            res = None
            for l in reversed(pr.stdout.strip().splitlines()):
                if l.startswith("{"):
                    try: res = json.loads(l); break
                    except Exception: pass
            ticks = [l for l in pr.stderr.splitlines() if l.startswith("MIP: TICKS cpu")]
            prog = [l for l in pr.stderr.splitlines() if re.match(r"MIP: +[0-9.]+s nodes", l)]
            tk = re.search(r"total (\d+)", ticks[-1]).group(1) if ticks else None
            lpit = re.search(r"lp_iters (\d+)", prog[-1]).group(1) if prog else None
            row = {"problem": p, "seed": seed, "rep": rep, "arm": arm, "threads": TH, "tl": TL, "result": res or {"status": "crash", "rc": pr.returncode},
                   "ticks_total": tk, "lp_iters": lpit, "wall": round(time.time() - t0, 2), "at": time.strftime("%m-%d %H:%M:%S")}
            with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
            r = row["result"]
            print(p, seed, rep, arm, r.get("status"), r.get("nodes"), r.get("objective"), round(r.get("time", 0), 2), tk, lpit, flush=True)
