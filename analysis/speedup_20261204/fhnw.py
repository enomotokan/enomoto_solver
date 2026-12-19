"""10 節: fhnw-binpack4-4 の木の秒の揺れが今日の既定化 (LCGBANK=pi・LSBOOST=od) によるかの切り分け。同じ機械で 300 秒、種 1〜3。
1T: def・lcg0 (ENOMOTO_MIP_LCGBANK=0)・lso (ENOMOTO_MIP_LSBOOST=o)・both (両方を戻す)。4T: def・both。
python analysis/speedup_20261204/fhnw.py → fhnw.jsonl と logs7/ (途中から再開できる。2 時間で止まったら同じコマンドで続ける)"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
ARMS = {"def": {}, "lcg0": {"ENOMOTO_MIP_LCGBANK": "0"}, "lso": {"ENOMOTO_MIP_LSBOOST": "o"}, "both": {"ENOMOTO_MIP_LCGBANK": "0", "ENOMOTO_MIP_LSBOOST": "o"}}
PLAN = [(1, s, a) for s in (1, 2, 3) for a in ARMS] + [(4, s, a) for s in (1, 2, 3) for a in ("def", "both")]
OUT = D / "fhnw.jsonl"; L = D / "logs7"; L.mkdir(exist_ok=True)
done = {(r["threads"], r["seed"], r["cfg"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
commit = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for th, seed, cfg in PLAN:
    if (th, seed, cfg) in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", **ARMS[cfg]})
    log = L / f"t{th}_{cfg}_s{seed}.log"
    with open(log, "w") as ef:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache/fhnw-binpack4-4.mps"), "--time-limit", "300", "--threads", str(th)],
                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=1000)
    try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash"}  # noqa: BLE001
    res.pop("trace", None)
    with open(OUT, "a") as f: f.write(json.dumps({"threads": th, "seed": seed, "cfg": cfg, "result": res, "commit": commit}) + "\n")
    print(th, seed, cfg, res.get("status"), res.get("time"), res.get("nodes"), flush=True)
print("FHNW_DONE")
