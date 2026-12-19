"""試作 ENOMOTO_MIP_TPOOL を、診断 ENOMOTO_MIP_LCGWASTE を入れて既定と比べる: python run.py 問題:秒,... 種,... 設定,... [スレッド数]
設定: def = 既定、tp = ENOMOTO_MIP_TPOOL=1。どちらも ENOMOTO_MIP_LCGWASTE=1 で回す (診断の伝播の秒が両方に入る)。名前の後ろの数字は
再計測の印。ログは logs/ (gzip、コミットしない)。
結果は res.jsonl に (同じ (問題, 設定, 種, スレッド数) は飛ばす)。行には LCGWASTE の最後の行と LCGTHREAD の最後の行 (どちらも JSON) をそのまま入れる。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
(D / "logs").mkdir(exist_ok=True)
jobs = [(a, float(c)) for a, c in (x.split(":") for x in sys.argv[1].split(","))]
seeds = [int(s) for s in sys.argv[2].split(",")]
cfgs = sys.argv[3].split(",")
th = int(sys.argv[4]) if len(sys.argv) > 4 else 4
OUT = D / "res.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["seed"], r["threads"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
LT = re.compile(r"^LCGTHREAD: (\{.*\})$")
LW = re.compile(r"^LCGWASTE: (\{.*\})$")
for p, tl in jobs:
    for seed in seeds:
        for c in cfgs:
            if (p, c, seed, th) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            if c.rstrip("0123456789") == "tp":
                env["ENOMOTO_MIP_TPOOL"] = "1"
            env.update(ENOMOTO_MIP_LCGWASTE="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
            log = D / "logs" / f"{p}_{c}_s{seed}_t{th}.log"
            t0 = time.time()
            with open(log, "w") as f:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(int(tl)), "--threads", str(th)], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl + 900)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash"}
            res.pop("x", None)
            txt = log.read_text(errors="replace").splitlines()
            lt = [json.loads(m[1]) for m in map(LT.search, txt) if m]
            lw = [json.loads(m[1]) for m in map(LW.search, txt) if m]
            mc = [m for m in map(re.compile(r"MEMCAP: tid 0 limit (\d+) MB peak rss (\d+) MB").search, txt) if m]
            row = {"problem": p, "cfg": c, "seed": seed, "threads": th, "tl": tl, "result": res, "lcgt": lt[-1] if lt else None, "waste": lw[-1] if lw else None,
                   "peak_rss_mb": int(mc[-1][2]) if mc else None, "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
                fo.write(fi.read())
            log.unlink()
            print(p, c, seed, th, res.get("status"), res.get("time"), bool(lw), flush=True)
print("ALLDONE")
