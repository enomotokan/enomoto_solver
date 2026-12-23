"""段 2: 書き出したサブ MIP を双方の解き手に 1T で解かせる。python3 cross.py 項目,... (項目 = <highs|ours>/<問題>/<番号>:<打ち切り値か ->)
解き手: Hs = 計測用 HiGHS の単独 (ノード 200、60 秒。objective_bound は渡すが、単独の求解では HiGHS が無限大に戻すので打ち切り値は効かない)、
Hb = 計測用 HiGHS を solveSubMip と同じ設定で (as_submip.patch、打ち切り値あり、親の基底・擬似費用・clique 表なし)、Os = 当方をサブ MIP の設定で (ENOMOTO_MIP_DEBUG_AS_SUBMIP=1、ノード 500、60 秒)、
Osc = Os の根のカットを 5 ラウンドに (SUBMIP_HIGHS=-sc)、Of = 当方の外側の求解 (60 秒)。打ち切り値は ENOMOTO_MIP_CUTOFF・objective_bound。結果 res2.jsonl、ログ logs2/ (続きから)。
注: Os は外側から出したときだけの打ち切り (6 手間秒の期限・成果連動) は入らない。実際の結果は段 1 のログにある。"""
import atexit, gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]; W = Path(os.environ["SUBMIPDIFF_WORK"]); WT = Path("/home/user/es_x")
TL = int(os.environ.get("TL", "60")); ARMS = os.environ.get("ARMS", "Hs,Os,Of").split(",")
OUT = D / "res2.jsonl"; LOGS = D / "logs2"; LOGS.mkdir(exist_ok=True)
MARK = ROOT / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat submipdiff 段 2\n")
atexit.register(lambda: MARK.unlink(missing_ok=True))
done = {(r["item"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith(("ENOMOTO_", "HIGHS_"))}; env0["OPENBLAS_NUM_THREADS"] = "1"
for spec in sys.argv[1].split(","):
    it, cut = spec.rsplit(":", 1); mps = W / "dump" / f"{it}.mps"
    for a in ARMS:
        if (it, a) in done: continue
        env = dict(env0); t0 = time.time()
        if a[0] == "H":
            if a == "Hb": env["HIGHS_AS_SUBMIP"] = "1"
            pr = subprocess.run([str(W / "hsrc/build/bin/highs"), str(mps), str(TL), "1", cut, "200"], env=env, capture_output=True, text=True, cwd=W, timeout=TL * 3 + 60)
            m = re.search(r"^RESULT status (.*) obj (\S+) bound (\S+) nodes (\S+) time (\S+)", pr.stdout, re.M)
            res = dict(status=m[1], objective=float(m[2]), bound=float(m[3]), nodes=int(m[4]), time=float(m[5])) if m else {"status": "crash"}
        else:
            env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
            if cut != "-": env["ENOMOTO_MIP_CUTOFF"] = cut
            if a == "Osc": env["ENOMOTO_MIP_SUBMIP_HIGHS"] = "-sc"
            if a in ("Os", "Osc"): env.update(ENOMOTO_MIP_DEBUG_AS_SUBMIP="1", ENOMOTO_MIP_NODE_LIMIT="500")
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"], env=env, capture_output=True, text=True, cwd="/", timeout=TL * 3 + 60)
            L = [l for l in pr.stdout.splitlines() if l.startswith("{")]; res = json.loads(L[-1]) if L else {"status": "crash"}
        with gzip.open(LOGS / f"{it.replace('/', '_')}_{a}.log.gz", "wt") as f: f.write(pr.stdout + "\n" + pr.stderr)
        with open(OUT, "a") as f: f.write(json.dumps({"item": it, "cutoff": cut, "arm": a, "tl": TL, "result": res}) + "\n")
        print(it, cut, a, res.get("status"), res.get("objective"), res.get("nodes"), res.get("time"), flush=True)
