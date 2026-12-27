"""根で tableau 行のために一から分解した秒 (控えなしの分) が、根の何 % かを数える。python3 binvcnt.py <問題の一覧.json> <出力.jsonl>
1T・種 1・上限 300 秒、ENOMOTO_MIP_BINV_FACT_LOG=1 で、最初の `MIP: cut loop done` (外側の最初の根のカットのループの終わり) まで読む (続きから)。
根の時刻は、それまでの最後の `cut round ...: N cuts ... (秒)` の秒 (ログの時計、前処理の後から)"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
probs, out = json.load(open(sys.argv[1])), Path(sys.argv[2])
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
sys.path.insert(0, str(MAIN / "scripts")); import run_miplib_benchmark as rb  # noqa
for p in probs:
    if p in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(MAIN / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_BINV_FACT_LOG="1")
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", "300", "--threads", "1"],
                          env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
    r = {"problem": p, "n_fact": 0, "n_nocache": 0, "secs": 0.0, "secs_nocache": 0.0, "root_t": None, "rounds": 0, "end": "eof"}
    last_nocache = False
    for l in pr.stderr:
        if l.startswith("BINV_FACT:"): last_nocache = "no cache" in l
        elif l.startswith("BINV_FACT_SECS"):
            s = float(l.split()[1]); r["n_fact"] += 1; r["secs"] += s
            if last_nocache: r["n_nocache"] += 1; r["secs_nocache"] += s
        elif (m := re.match(r"MIP: cut round \d+: \d+ cuts .*\(([0-9.]+)s\)\s*$", l)): r["root_t"] = float(m[1]); r["rounds"] += 1
        elif l.startswith("MIP: cut loop done"): r["end"] = "loop"; break
    pr.kill(); pr.wait(); r["wall"] = round(time.time() - t0, 1)
    r["share"] = r["secs_nocache"] / r["root_t"] if r["root_t"] else None
    open(out, "a").write(json.dumps(r) + "\n")
    if r["share"] and r["share"] > 0.01: print(p, round(100 * r["share"], 2), r["n_nocache"], round(r["secs_nocache"], 2), r["root_t"], flush=True)
