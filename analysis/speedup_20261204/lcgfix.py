"""11 節: LCGBANK の直し (ENOMOTO_MIP_LCGBANK_FIX=ac、既定) の確かめ。同じ機械で順に回す:
python analysis/speedup_20261204/lcgfix.py → lcgfix.jsonl・logs8/ (途中から再開できる。2 時間で止まったら同じコマンドで続ける)。
腕: new (既定 = 直した形)、old (ENOMOTO_MIP_LCGBANK_FIX=0、直す前)、lcg0 (ENOMOTO_MIP_LCGBANK=0、LCG なし。LCG が効く問題の得を見る)。
fhnw-binpack4-4 の old・lcg0 は 10 節 (fhnw.jsonl) の def・lcg0 と同じ版の結果があるので new だけ回す。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
ARMS = {"new": {}, "old": {"ENOMOTO_MIP_LCGBANK_FIX": "0"}, "lcg0": {"ENOMOTO_MIP_LCGBANK": "0"}}
PLAN = ([("fhnw-binpack4-4", th, s, 300, "new") for th in (1, 4) for s in (1, 2, 3)]
        + [("mzzv42z", 1, s, 60, a) for s in (1, 2, 3) for a in ARMS]
        + [("chromaticindex512-7", 1, 1, 600, a) for a in ARMS]
        + [("bnatt500", 1, s, 600, a) for s in (1, 2, 3) for a in ARMS])
OUT = D / "lcgfix.jsonl"; L = D / "logs8"; L.mkdir(exist_ok=True)
done = {(r["problem"], r["threads"], r["seed"], r["cfg"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
commit = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for p, th, seed, tl, cfg in PLAN:
    if (p, th, seed, cfg) in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", **ARMS[cfg]})
    with open(L / f"{p}_t{th}_{cfg}_s{seed}.log", "w") as ef:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(tl), "--threads", str(th)],
                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=tl + 600)
    try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash"}  # noqa: BLE001
    res.pop("trace", None)
    with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "threads": th, "seed": seed, "tl": tl, "cfg": cfg, "result": res, "commit": commit}) + "\n")
    print(p, th, seed, cfg, res.get("status"), res.get("time"), res.get("nodes"), flush=True)
print("LCGFIX_DONE")
