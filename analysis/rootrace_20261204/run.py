"""ROOTRACE の確かめ: python run.py 問題:スレッド:種:印 [...] → res.jsonl に 1 行ずつ (同じ名前は飛ばす)。ログは logs/名前.log (コミットしない)。
呼び方は scripts/run_miplib_benchmark.py の --worker-ours (analysis/rootsample_20261203/run.py と同じ)。`ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1`。
印: base (既定) / rr (`ENOMOTO_MIP_ROOTRACE=1`) / rrc (`=c`、主が勝ったら主のループを続ける)。秒は TL (既定 300)。同時に 1 つ。OUT で書き出す先を変えられる (既定 res.jsonl)。
ログから ROOTRACE の行・裏のカットの置き換えの行・根の下界の行を keep に残す。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = int(os.environ.get("TL", "300"))
EXTRA = {"base": {}, "rr": {"ENOMOTO_MIP_ROOTRACE": "1"}, "rrc": {"ENOMOTO_MIP_ROOTRACE": "c"}}
OUT = D / os.environ.get("OUT", "res.jsonl")
KEEP = re.compile(r"ROOTRACE|background cuts: \d+ rounds|background cuts: waited|MIP: root LP [-0-9]|optface start|MIP: solve returned|root bound|cut loop: ")
done = {json.loads(l)["name"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
(D / "logs").mkdir(exist_ok=True)
for arg in sys.argv[1:]:
    prob, th, seed, tag = arg.split(":")
    name = f"{prob}_t{th}_s{seed}_{tag}_tl{TL}"
    if name in done:
        continue
    mps = rb.fetch(prob, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1")
    env.update(EXTRA[tag])
    cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", th]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 900)
    (D / "logs" / f"{name}.log").write_text(p.stderr)
    try:
        res = json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "rc": p.returncode}
    res.pop("trace", None)
    keep = [l[:400] for l in p.stderr.splitlines() if KEEP.search(l)]
    row = {"name": name, "problem": prob, "threads": int(th), "seed": int(seed), "tag": tag, "tl": TL, "result": res, "wall": round(time.time() - t0, 1),
           "keep": keep, "at": time.strftime("%H:%M:%S")}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(name, res.get("status"), res.get("objective"), res.get("root_bound"), round(res.get("time") or 0, 1), res.get("nodes"), flush=True)
print("all-done")
