"""道筋が切・入で同じ問題の 1 反復あたりの秒と 1T の決定性: python3 perit.py 結果.jsonl 作業木 MPS の置き場 問題:種,... 回数
回ごとに腕の順を入れ替えて直列に回す (1T、300 秒)。続きから回る。計測中の印を置く"""
import atexit, json, os, re, signal, subprocess, sys, time
from pathlib import Path
OUT, WT, INST, REP = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[5])
MAIN = Path(__file__).resolve().parents[2]
MARK = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat pricedrop {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1")
done = {(r["problem"], r["seed"], r["rep"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
for rep in range(REP):
    for i, ps in enumerate(sys.argv[4].split(",")):
        p, s = ps.split(":")
        for arm in (("on", "off") if (i + rep) % 2 else ("off", "on")):
            if (p, int(s), rep, arm) in done: continue
            env = dict(env0, ENOMOTO_T_MIP_SEED=s, **({"ENOMOTO_T_PRICE_DROP": "1"} if arm == "on" else {}))
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(INST / f"{p}.mps.gz"), "--time-limit", "300", "--threads", "1"],
                                env=env, capture_output=True, text=True, cwd="/")
            res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash"})
            num = lambda pat: (lambda m: m and [int(x) for x in m.groups()])(re.search(pat, pr.stderr))
            r = {"problem": p, "seed": int(s), "rep": rep, "arm": arm, "kept": num(r"small rho rows kept (\d+)"),
                 "it": num(r"RANGECHK: dual simplex iterations (\d+) \(polish calls (\d+), polish iterations (\d+)"),
                 **{x: res.get(x) for x in ("status", "objective", "nodes", "time")}}
            with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
            print(p, s, rep, arm, r["status"], r["time"], r["it"], flush=True)
