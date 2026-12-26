"""4 つの直しの効き: 効くはずの問題を前後の版で 1 スレッド・種 1・上限 250 秒、1 本ずつ交互に解き (ENOMOTO_MIP_LOG=1)、結果とログを残す。
上限で止まる問題が多いので、同じところまで進んだ秒は eff_ana.py がログの同じ行どうしで比べる。
python3 eff.py [問題,...] → res_eff.jsonl (続きから)、ログは $PERFDIR/eff_<問題>_<腕>.log.gz (コミットしない)"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = sys.argv[1].split(",") if len(sys.argv) > 1 else ["cost266-UUE", "supportcase12", "neos-5188808-nattai", "s100", "proteindesign122trx11p8", "eilA101-2"]
ARMS = {"before": Path("/home/user/es_b"), "after": Path("/home/user/es_a")}
OUT = D / "res_eff.jsonl"; PD = Path(os.environ.get("PERFDIR", "/home/user/perf_w2"))
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = MAIN / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat waste2 eff\nstart {time.strftime('%m-%d %H:%M')}\n")
try:
    for i, p in enumerate(P):
        mps = rb.fetch(p, MAIN / ".miplib_cache")
        for arm in (["before", "after"] if i % 2 == 0 else ["after", "before"]):
            if (p, arm) in done: continue
            wt = ARMS[arm]
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(wt / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
            r = subprocess.run([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "250", "--threads", "1"],
                               cwd="/", env=env, capture_output=True, text=True)
            res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
            gzip.open(PD / f"eff_{p}_{arm}.log.gz", "wt").write(r.stderr)
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "arm": arm, "status": res["status"], "nodes": res["nodes"], "objective": res["objective"], "bound": res["bound"], "time": res["time"]}) + "\n")
            print(p, arm, res["status"], res["nodes"], res["objective"], round(res["time"], 1), flush=True)
finally:
    MARK.unlink(missing_ok=True)
