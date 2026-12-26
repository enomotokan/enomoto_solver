"""係数が全部 1 の問題で、1T の尺度の競争の写しが実際に始まるか (上限 L までに尺度なしが終わらないか) を数える。
python3 copystart.py <問題の一覧.json> <出力.jsonl>: ENOMOTO_DEBUG_RACE=1 ENOMOTO_MIP_G5SEQ_SAME=1 で上限 300 秒、根の LP の行まで読む (続きから)。
写しのスレッドに番が回ると `MIP G5SEQ scale: Ruiz factors different from 1` の行が出る"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
probs, out = json.load(open(sys.argv[1])), Path(sys.argv[2])
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
sys.path.insert(0, str(MAIN / "scripts")); import run_miplib_benchmark as rb  # noqa
for p in probs:
    if p in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(MAIN / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_DEBUG_RACE="1", ENOMOTO_MIP_G5SEQ_SAME="1")
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", "300", "--threads", "1"],
                          env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
    r = {"problem": p, "copy_started": False, "root_lp": None}
    for l in pr.stderr:
        if "MIP G5SEQ scale: Ruiz factors different from 1" in l: r["copy_started"] = True; r["line"] = l.strip()
        m = re.match(r"MIP: root LP (\S+) \((\d+) iters, ([0-9.]+)s\)", l)
        if m: r["root_lp"] = [float(m[1]), int(m[2]), float(m[3])]; break
    pr.kill(); pr.wait(); r["wall"] = round(time.time() - t0, 1)
    open(out, "a").write(json.dumps(r) + "\n")
    if r["copy_started"]: print(p, r["root_lp"], flush=True)
