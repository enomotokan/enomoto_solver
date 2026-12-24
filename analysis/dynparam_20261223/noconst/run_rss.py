"""長い問題での暴走の確かめ (HEAD5): python3 run_rss.py res_rss.jsonl [作業木]
P58 の外の rel240 で 1T 600 秒が時間切れで、木が伸びる 6 問を、def・b2 と、cpass・pool だけの腕で 1T 300 秒・種 3 で解き、
RSS の最大 (子の rusage) と、NOCONST の診断の行 (周回の数・溜めの枠の最大) を残す。続きから回る。
環境変数 SRCVER (ビルドした版が HEAD と違うとき)・SEED (既定 3。3 以外は行に seed を足す)・PROBS (問題を絞る)・THREADS (既定 1)・ARMS (既定 def,b2,cpass,pool)。LCG の溜めの上限 (pool) は 1T では一度も届かないので、4T の ARMS=def,pool でも見る。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]; WT = Path(sys.argv[2]) if len(sys.argv) > 2 else MAIN
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
P = ["supportcase26", "graphdraw-domain", "glass4", "csched007", "neos-4338804-snowy", "seymour"]
P = os.environ["PROBS"].split(",") if os.environ.get("PROBS") else P; SEED = os.environ.get("SEED", "3")
OUT = Path(sys.argv[1]); done = {(r["problem"], r["arm"], r.get("seed", "3")) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = os.environ.get("SRCVER") or subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0 |= {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(WT / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": SEED, "ENOMOTO_MIP_THREADS": os.environ.get("THREADS", "1")}
(D / "logs_rss").mkdir(exist_ok=True)
T0 = time.time()
for p in P:
    mps = rb.fetch(p, MAIN / ".miplib_cache")
    for a in os.environ.get("ARMS", "def,b2,cpass,pool").split(","):
        if (p, a, SEED) in done: continue
        if time.time() - T0 > float(os.environ.get("MAXSEC", "1e9")): sys.exit("時間の区切り (続きから回る)")
        env = dict(env0, ENOMOTO_MIP_NOCONST="none" if a == "def" else a)  # none = 知らない名前 (値は既定のまま、診断だけ出る)
        o, e = D / "logs_rss/o.tmp", D / "logs_rss/e.tmp"
        with open(o, "w") as fo, open(e, "w") as fe:
            pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", os.environ.get("THREADS", "1")], env=env, stdout=fo, stderr=fe, cwd="/")
            _, st, ru = os.wait4(pr.pid, 0)
        ls = o.read_text().strip().splitlines(); er = e.read_text(errors="replace")
        res = json.loads(ls[-1]) if ls and ls[-1].startswith("{") else {"status": "crash", "rc": st}
        dg = [l for l in er.splitlines() if l.startswith("NOCONST diag")][-1:]
        with gzip.open(D / f"logs_rss/{p}_{a}_t{os.environ.get('THREADS', '1')}{'' if SEED == '3' else '_s' + SEED}.log.gz", "wt") as f: f.write(o.read_text() + er)
        r = {"problem": p, "arm": a, "seed": SEED, "src": SRC, "rss_mb": ru.ru_maxrss // 1024, "result": res, "diag": dg}
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(p, a, res.get("status"), round(res.get("time") or 0), "nodes", res.get("nodes"), "bound", res.get("bound"), "rss", r["rss_mb"], *dg, flush=True)
