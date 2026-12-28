"""7 節: 試作 `ENOMOTO_MIP_RENSWHY=x` の計測 (HEAD5 の 12-28 の依頼の (x))。1T・300 秒・種 1、×1 と q1 (permute_mps.py 種 1)。
腕: def (既定)、x (RENSWHY=x)、xl (x2: RENSWHY=xl、7.1 節、版は環境変数 W)、def2 (xl と同じ版の既定)、xb (x + 候補に退化した双対: HEURGAP=d・HEUR1T=r。map の 2 問だけ)。版は /home/user/es_rw (VERSION)。
問題ごとに腕を順に回す。結果は res_x.jsonl、ログ (要る行だけ) は logs3/<問題>_p<並び>_<腕>.log.gz。LIMIT 秒 (既定 6000) で区切る。"""
import gzip, json, os, subprocess, sys, time
D = os.path.dirname(os.path.abspath(__file__)); W = os.environ.get("W", "/home/user/es_rw"); C = "/home/user/enomoto_solver/.miplib_cache"; PM = "/home/user/perm_mps"
TL = 300; LIMIT = float(os.environ.get("LIMIT", "6000"))
PROBS = os.environ["PROBS"].split(",") if os.environ.get("PROBS") else ["neos-941313", "map14860-20", "map18", "neos-595904", "neos-633273", "neos-3216931-puriri", "satellites2-40", "neos-848589", "germanrr", "csched008", "triptim1"]
ARMS = {"def": {}, "def2": {}, "x": {"ENOMOTO_MIP_RENSWHY": "x"}, "xl": {"ENOMOTO_MIP_RENSWHY": "xl"}, "xb": {"ENOMOTO_MIP_RENSWHY": "x", "ENOMOTO_MIP_HEURGAP": "d", "ENOMOTO_MIP_HEUR1T": "r"}}
KEEP = ("RENSWHY", "TRSTAT: tree start", "MIP: new incumbent", "MIP: root heuristic", "{\"status\"")
res = os.path.join(D, "res_x.jsonl"); done = set()
if os.path.exists(res):
    for l in open(res):
        r = json.loads(l); done.add((r["problem"], r["perm"], r["arm"]))
os.makedirs(os.path.join(D, "logs3"), exist_ok=True)
open("/home/user/enomoto_solver/.git/measuring", "w").write(str(os.getpid()))
t0 = time.time(); ver = open(os.path.join(W, "VERSION")).read().strip().replace("\n", " ")
try:
    for p in PROBS:
        for perm in (0, 1):
            arms = os.environ["ARMLIST"].split(",") if os.environ.get("ARMLIST") else ["def", "x"] + (["xb"] if p.startswith("map") else [])
            if perm == 1: arms = arms[::-1]
            for a in arms:
                if (p, perm, a) in done: continue
                if time.time() - t0 > LIMIT: print("区切り"); sys.exit(0)
                f = f"{C}/{p}.mps" if perm == 0 else f"{PM}/{p}_p1.mps"
                env = dict(os.environ, PYTHONPATH=f"{W}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_SUBMIP_VERBOSE="1", ENOMOTO_T_MIP_SEED="1", **ARMS[a])
                ts = time.time()
                out = subprocess.run(["timeout", str(TL + 120), "python3", f"{W}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", str(TL), "--threads", "1"], env=env, capture_output=True, text=True)
                lines = (out.stdout + out.stderr).splitlines()
                with gzip.open(os.path.join(D, "logs3", f"{p}_p{perm}_{a}.log.gz"), "wt") as g:
                    g.write("\n".join(l for l in lines if l.startswith(KEEP) or "RENSWHY" in l) + "\n")
                last = next((l for l in reversed(lines) if l.startswith("{")), None)
                r = json.loads(last) if last else {"status": "error"}
                r.pop("trace", None)
                row = dict(problem=p, perm=perm, arm=a, tl=TL, src=ver, result=r, wall=round(time.time() - ts, 1), at=time.strftime("%m-%d %H:%M:%S", time.gmtime()))
                open(res, "a").write(json.dumps(row) + "\n")
                print(p, perm, a, r.get("status"), r.get("objective"), round(r.get("time", 0) or 0, 1), flush=True)
    print("all-done")
finally:
    os.remove("/home/user/enomoto_solver/.git/measuring")
