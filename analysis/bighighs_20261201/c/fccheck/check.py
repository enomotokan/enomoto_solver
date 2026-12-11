"""P の 58 問で、固定費用のネットワーク型の判定 (緩めた根のカット選択、FC_TABSEL が働く条件) が出るかを数える。
python check.py → fc.jsonl。1 スレッド・種 1・20 秒、ENOMOTO_MIP_LOG=1 の標準エラーから
「fixed-charge network structure: relaxed root cut selection」と「fixed-charge check」の行を拾う。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[3]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
sh = json.loads((D.parent / "p/shards.json").read_text())["shards"]
probs = sorted({x[0] for s in sh for x in s})
OUT = D / "fc.jsonl"
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
for p in probs:
    if p in done: continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1"})
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "20", "--threads", "1"],
                        cwd=WT, env=env, capture_output=True, text=True, timeout=400)
    relaxed = pr.stderr.count("relaxed root cut selection")
    checks = [l.strip() for l in pr.stderr.splitlines() if "fixed-charge check" in l][:4]
    with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "relaxed": relaxed, "checks": checks}) + "\n")
    print(p, relaxed, checks[:1], flush=True)
