"""試作 `ENOMOTO_MIP_DLSTRICT=1` の確かめ (5 節): 研磨の外で上限を越えていた問題を、既定 (OVERRUN_DL=1u が既定の版) と `DLSTRICT=1` で回す。
種 1。同じ (問題, スレッド, 上限) の 2 つは続けて回す。結果は res_ds.jsonl に足す (途中から再開できる)。外から上限 + 300 秒で止める。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
JOBS = [("roi5alpha10n8", 1, 60), ("neos-5114902-kasavu", 1, 120), ("neos-4647030-tutaki", 1, 120), ("neos-873061", 4, 120),
        ("snp-02-004-104", 1, 120), ("neos-5114902-kasavu", 4, 120), ("neos-3402454-bohle", 4, 600)]
CFGS = {"def": {}, "ds": {"ENOMOTO_MIP_DLSTRICT": "1"}}
OUT = D / "res_ds.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["threads"], r["tl"]))
for p, th, tl in JOBS:
    for c, ev in CFGS.items():
        if (p, c, th, tl) in done:
            continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1", **ev})
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 300)
            res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            result = json.loads(res[-1]) if res else {"status": "crash"}
        except subprocess.TimeoutExpired:
            result = {"status": "killed"}
        row = {"problem": p, "cfg": c, "threads": th, "tl": tl, "wall": round(time.time() - t0, 1), "result": result}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, c, th, tl, result.get("status"), result.get("time"), result.get("objective"), row["wall"], flush=True)
