"""9 節: satellites2-40・satellites2-60-fs を 4T・600 秒・種 1 で、既定 (def) と FM 毎回り (fmr: `ENOMOTO_MIP_FMELIM=ra`) で測る (HEAD5 の 12-28 の依頼)。
並びは ×1 の 2 つ: REORDER 既定 (`h`) と `ENOMOTO_MIP_REORDER=0`。結果は res_sat.jsonl、ログ (要る行) は logs5/。版は環境変数 W (既定 /home/user/es_rw5)。"""
import gzip, json, os, re, subprocess, time
D = os.path.dirname(os.path.abspath(__file__)); W = os.environ.get("W", "/home/user/es_rw5"); C = "/home/user/enomoto_solver/.miplib_cache"
TL = 600
res = os.path.join(D, "res_sat.jsonl"); done = set()
if os.path.exists(res):
    for l in open(res): r = json.loads(l); done.add((r["problem"], r["reorder"], r["arm"]))
os.makedirs(os.path.join(D, "logs5"), exist_ok=True)
open("/home/user/enomoto_solver/.git/measuring", "w").write(str(os.getpid()))
ver = open(os.path.join(W, "VERSION")).read().strip()
KEEP = ("TRSTAT", "MIP: new incumbent", "MIP: presolve: rows", "FMELIM", "MIP: root LP", "{\"status\"", "MIP: restart")
try:
    for p in ("satellites2-40", "satellites2-60-fs"):
        for reo in ("d", "0"):
            for a in (("def", "fmr") if reo == "d" else ("fmr", "def")):
                if (p, reo, a) in done: continue
                env = dict(os.environ, PYTHONPATH=f"{W}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_DEBUG_FMELIM="1")
                if a == "fmr": env["ENOMOTO_MIP_FMELIM"] = "ra"
                if reo != "d": env["ENOMOTO_MIP_REORDER"] = reo
                ts = time.time()
                out = subprocess.run(["timeout", str(TL + 300), "python3", f"{W}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{C}/{p}.mps", "--time-limit", str(TL), "--threads", "4"], env=env, capture_output=True, text=True)
                lines = (out.stdout + out.stderr).splitlines()
                with gzip.open(os.path.join(D, "logs5", f"{p}_r{reo}_{a}.log.gz"), "wt") as g: g.write("\n".join(l for l in lines if l.startswith(KEEP)) + "\n")
                last = next((l for l in reversed(lines) if l.startswith("{")), None)
                r = json.loads(last) if last else {"status": "error"}; r.pop("trace", None)
                ts0 = next((float(m.group(1)) for l in lines for m in [re.search(r"TRSTAT: tree start outer ([\d.]+)", l)] if m), None)
                row = dict(problem=p, reorder=reo, arm=a, tl=TL, threads=4, src=ver, tree_start=ts0, result=r, wall=round(time.time() - ts, 1))
                open(res, "a").write(json.dumps(row) + "\n")
                print(p, reo, a, r.get("status"), r.get("objective"), r.get("bound"), r.get("root_bound"), ts0, round(r.get("time", 0) or 0, 1), flush=True)
    print("all-done")
finally:
    os.remove("/home/user/enomoto_solver/.git/measuring")
