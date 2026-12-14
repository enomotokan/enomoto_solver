"""作り直しの各段の決定性の確かめ: P58 (analysis/lcggain_20261208/p58.json) を 1T・種 1・60 秒で解き、状態・目的値・ノード数・LP の反復を
1 行ずつ書く。python analysis/sepstate_20261214/determ.py 出力.jsonl [環境変数=値 ...]。入っている enomoto_solver で解く。
2 つの出力は cmp.py で比べる (時間切れの回は打ち切りの時刻で道筋が分かれるので、最適・実行不能の回だけを比べる)"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
out = Path(sys.argv[1])
extra = dict(a.split("=", 1) for a in sys.argv[2:])
done = {json.loads(l)["problem"] for l in out.read_text().splitlines()} if out.exists() else set()
for p in P58:
    if p in done:
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(extra); env["ENOMOTO_MIP_THREADS"] = "1"; env["ENOMOTO_T_MIP_SEED"] = "1"
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", "1"],
                       capture_output=True, text=True, env=env, timeout=400)
    try:
        res = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "returncode": r.returncode}
    row = {"problem": p, "status": res.get("status"), "objective": res.get("objective"), "nodes": res.get("nodes"), "lp_iterations": res.get("lp_iterations"), "time": res.get("time")}
    with out.open("a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, row["status"], row["nodes"], row["objective"], flush=True)
