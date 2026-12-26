"""札が働くかだけを見る: python3 fire.py <問題の一覧.json> <スレッド数> <出力.jsonl> [ENV=VAL ...]
各問題を上限 60 秒で解き、`solving the root LP` の行 (前処理の終わり) か終わりまで読んで、`VBCLQ_E_ONCE` の行が出たかを記録する (続きから)"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
probs, th, out = json.load(open(sys.argv[1])), sys.argv[2], Path(sys.argv[3])
extra = dict(a.split("=", 1) for a in sys.argv[4:])
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
sys.path.insert(0, str(MAIN / "scripts")); import run_miplib_benchmark as rb  # noqa
for p in probs:
    if p in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(MAIN / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=th, **extra)
    pr = subprocess.Popen([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", "60", "--threads", th],
                          env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
    fired = vb = 0
    for l in pr.stderr:
        fired += "VBCLQ_E_ONCE" in l; vb += "VB01 on the presolved problem" in l
        if l.startswith("MIP: solving the root LP"): break
    pr.kill(); pr.wait()
    open(out, "a").write(json.dumps({"problem": p, "threads": th, "fired": fired, "vb01": vb}) + "\n")
    if fired: print(p, th, "fired", fired, flush=True)
