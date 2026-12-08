"""学び直しの訳を数える: python analysis/lcgdup_20261208/run.py [上限秒] [設定名] [追加の環境変数 K=V ...] → res.jsonl に 1 行ずつ足す。
既定の道筋 (4T、種 1) に診断 ENOMOTO_MIP_LCGDUP=1 を付けて回し、標準エラーの LCGDUP・LCGTHREAD・PRELCG の要約の行を残す。
ソルバーは同時に 1 つ。止めても同じコマンドで続きから回る (同じ (問題, 設定) の行があれば飛ばす)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
TL = int(sys.argv[1]) if len(sys.argv) > 1 else 120
CFG = sys.argv[2] if len(sys.argv) > 2 else "def"
EXTRA = dict(a.split("=", 1) for a in sys.argv[3:])
PROBS = ["assign1-5-8", "net12", "milo-v12-6-r2-40-1", "neos5", "noswot"]
OUT = D / "res.jsonl"
done = {(json.loads(l)["problem"], json.loads(l)["cfg"]) for l in OUT.read_text().splitlines() if l.strip()} if OUT.exists() else set()
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
print("版:", COMMIT, CFG, EXTRA, flush=True)
for p in PROBS:
    if (p, CFG) in done: continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "4", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LCGDUP": "1", "ENOMOTO_MIP_LOG": "1"}); env.update(EXTRA)
    t0 = time.time()
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "4"],
                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
        ef.seek(0); lines = ef.readlines()
    try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    keep = [l.strip()[:4000] for l in lines if l.startswith(("LCGDUP: ", "LCGTHREAD: {")) or "PRELCG summary" in l]
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": CFG, "env": EXTRA, "tl": TL, "commit": COMMIT, "status": res.get("status"), "time": res.get("time"),
                            "objective": res.get("objective"), "lines": keep, "wall": round(time.time() - t0, 1)}) + "\n")
    print(p, CFG, res.get("status"), res.get("time"), flush=True)
