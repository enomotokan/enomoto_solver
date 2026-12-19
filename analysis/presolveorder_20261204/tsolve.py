"""turama の固定の差が求解に効くかを比べる (README 6 節): python analysis/presolveorder_20261204/tsolve.py 問題 [設定 ...]
- 設定 (CFGS): def = 既定、ord1・ord4 = 行・列を種 1・4 で並べ替えて解く (診断 ENOMOTO_MIP_DIAG_SOLVEORDER)、
  rpw = ORBPP_REPROBE の手間の上限を外す (ENOMOTO_T_MIP_ORBPP_REPROBE_WORK=100000)。
- 1 スレッドと 4 スレッド、種 1、時間の上限 60 秒。res_tsolve.jsonl に 1 行ずつ足す (同じ (問題, 設定, スレッド) があれば飛ばす)。
- ログ (ENOMOTO_MIP_LOG) から前処理・根の要所の行を残す (ORBPP_REPROBE・前処理の後の大きさ・根の LP)。ソルバーは同時に 1 つ。"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(D))
from run import fetch, rss_mb  # noqa: E402
CFGS = {"def": {}, "ord1": {"ENOMOTO_MIP_DIAG_SOLVEORDER": "1"}, "ord4": {"ENOMOTO_MIP_DIAG_SOLVEORDER": "4"},
        "rpw": {"ENOMOTO_T_MIP_ORBPP_REPROBE_WORK": "100000"}}
KEEP = re.compile(r"ORBPP_REPROBE|presolve finished|presolved problem|root LP|first LP|presolve: rows|MIP: root|rows .* cols .* nonzeros")
OUT = D / "res_tsolve.jsonl"
p = sys.argv[1]
cfgs = sys.argv[2:] or list(CFGS)
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l); done.add((r["problem"], r["cfg"], r["threads"]))
mps = fetch(p)
for th in (1, 4):
    for cfg in cfgs:
        if (p, cfg, th) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = str(th); env["ENOMOTO_T_MIP_SEED"] = "1"; env["ENOMOTO_MIP_LOG"] = "1"
        t0 = time.time(); peak = 0.0; killed = False
        with tempfile.TemporaryFile("w+") as ef:
            pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "60", "--threads", str(th)],
                                  cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
            while pr.poll() is None:
                peak = max(peak, rss_mb(pr.pid)); time.sleep(0.2)
                if time.time() - t0 > 360: pr.kill(); killed = True; break
            out, _ = pr.communicate()
            ef.seek(0); lines = [l.rstrip()[:300] for l in ef if KEEP.search(l)][:40]
        try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
        with open(OUT, "a") as fo:
            fo.write(json.dumps({"problem": p, "cfg": cfg, "threads": th, "result": res, "peak_mb": round(peak), "wall": round(time.time() - t0, 1),
                                 "log": lines, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, cfg, th, res.get("status"), res.get("objective"), res.get("bound"), res.get("root_bound"), res.get("first_solution_time"), flush=True)
