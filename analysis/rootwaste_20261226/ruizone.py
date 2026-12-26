"""尺度の係数が全部 1 になる問題を数える (診断 ENOMOTO_MIP_RUIZ_ONE_DIAG=x)。python3 ruizone.py <問題の一覧.json> <スレッド数> <出力.jsonl>
各問題を上限 120 秒で解き、`RUIZ_ONE` の行 (尺度の競争に入った。そこで終わる) か、根の LP の解けた行・終わりまで読む (続きから)"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
probs, th, out = json.load(open(sys.argv[1])), sys.argv[2], Path(sys.argv[3])
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
sys.path.insert(0, str(MAIN / "scripts")); import run_miplib_benchmark as rb  # noqa
for p in probs:
    if p in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(MAIN / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=th, ENOMOTO_MIP_RUIZ_ONE_DIAG="x")
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", "120", "--threads", th],
                          env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
    r = {"problem": p, "threads": th, "race": None, "k": None, "n": None, "end": "eof"}
    for l in pr.stderr:
        m = re.match(r"RUIZ_ONE (\S+) (\d+) of (\d+)", l)
        if m: r.update(race=m[1], k=int(m[2]), n=int(m[3]), end="ruiz"); break
        if l.startswith("MIP: root LP ") and " iters, " in l: r["end"] = "rootlp"; break
    pr.kill(); pr.wait(); r["wall"] = round(time.time() - t0, 1)
    open(out, "a").write(json.dumps(r) + "\n")
    if r["race"]: print(p, th, r["race"], r["k"], r["n"], flush=True)
