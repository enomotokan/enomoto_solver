"""4T の前処理の並列化の計測 (analysis/parlcg_20261213。dseunit_20261213/run.py の写しで、残す行に PRELCG P・PRBPAR を足した形。dseunit の版は centralrnd_20261212/run.py の写しで、残す行に ROOTLCG l・root LP work・SIMPLEX_SCALE を足した形。元は notsolved4t_20261212/run.py の写し、savsched_oom_20261211/run.py の写しで、残す行に WARNING・MEMCAP・TREE_DIAG を足した形): python run.py 問題:スレッド:種:印 [...] → res.jsonl に 1 行ずつ (同じ名前は飛ばす)。ログは logs/名前.log (コミットしない)。
呼び方は scripts/run_miplib_benchmark.py の --worker-ours (analysis/ipmprof_20261204/mip.py と同じ)。`ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1`。
印は tags.json の名前 (環境変数の組。base は既定)。秒は TL (既定 600)。同時に 1 つ。OUT で書き出す先を変えられる (既定 res.jsonl)。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = int(os.environ.get("TL", "600"))
EXTRA = json.loads((D / "tags.json").read_text())
OUT = D / os.environ.get("OUT", "res.jsonl")
KEEP = re.compile(r"MIP: solve returned|root bound|Result:|MIP: SYMKEEP|ORBGRP|ROWSYMH|MIP-INC|^MIP: symmetry: (none|[0-9]+ generator)|orbital fixing with|full orbitopes|orbitopes [0-9]+: fixed|restart cuts mapped|restart: substituted|MIP: TICKS|WARNING|MEMCAP|MIP_TREE_DIAG|MEMGUARD|interior rounding|ROOTLCG l|root LP work|SIMPLEX_SCALE:|PRELCG P: probing|PRBPAR:|PRELCG summary|PARLCG|SHRINK|PRECHAIN C|PRELCG round|PRELCG: carried")
done = {json.loads(l)["name"] for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
(D / "logs").mkdir(exist_ok=True)
COMMIT = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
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
    # 最大 RSS: 子の /proc/<pid>/status の VmHWM を 1 秒ごとに読む (終わる直前の値)
    ef = open(D / "logs" / f"{name}.log", "w")
    pr = subprocess.Popen(cmd, cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
    hwm = 0
    import threading
    out_box = []
    th_r = threading.Thread(target=lambda: out_box.append(pr.stdout.read()))
    th_r.start()
    while pr.poll() is None:
        try:
            for l in open(f"/proc/{pr.pid}/status"):
                if l.startswith("VmHWM:"):
                    hwm = max(hwm, int(l.split()[1]) // 1024)
        except OSError:
            pass
        if time.time() - t0 > TL + 900:
            pr.kill()
        time.sleep(1)
    th_r.join(); ef.close()
    class P: pass
    p = P(); p.stdout = out_box[0] if out_box else ""; p.returncode = pr.returncode
    p.stderr = (D / "logs" / f"{name}.log").read_text(errors="replace")
    try:
        res = json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "rc": p.returncode}
    res.pop("trace", None)
    keep = [l if ("SYMKEEP" in l or "TICKS" in l) else l[:400] for l in p.stderr.splitlines() if KEEP.search(l)]
    row = {"name": name, "problem": prob, "threads": int(th), "seed": int(seed), "tag": tag, "tl": TL, "result": res, "wall": round(time.time() - t0, 1), "hwm_mb": hwm, "rc": p.returncode,
           "keep": keep, "at": time.strftime("%H:%M:%S"), "commit": COMMIT}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(name, res.get("status"), res.get("objective"), res.get("root_bound"), round(res.get("time") or 0, 1), res.get("nodes"), f"hwm {hwm} MB", flush=True)
print("all-done")
