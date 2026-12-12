"""親の依頼 (利用者の発案): LCG の腕を指標で偏らせる形 (LCGGAP の d・t・c と m、analysis/lcg_20261202 21 節) の比べ。
設定 (どれも combo7 = HYBRID=elrapgtufn + NODEROLE=rtc に LCGGAP を付ける):
  c7 (su、偏らせない)、d (sud、根の d)、dm (sudm、1 − (1 − g)(1 − 根の d))、t (sut、木の途中も含む d)、
  c (suc、閉じたノードのうち実行不能の割合)、cm (sucm、1 − (1 − g)(1 − c))。
ENOMOTO_MIP_LOG つきで解き、ログを logs/ に、結果と指標 (最後の値・根の d・LCG の腕の当たりと秒) を res.jsonl に (同じ行は飛ばす)。
python run.py 問題:スレッド:秒,... 種,... 設定,...   (例: python run.py mzzv42z:1:60,bnatt500:1:600 1 c7,d,t)
名前の頭の h は HYBRID の h を足す (h、hd、hdm、ht、hc、hcm)"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
(D / "logs").mkdir(exist_ok=True)
BASE = {"ENOMOTO_MIP_HYBRID": "elrapgtufn", "ENOMOTO_MIP_NODEROLE": "rtc"}
GAP = {"c7": "su", "d": "sud", "dm": "sudm", "t": "sut", "c": "suc", "cm": "sucm"}
# 名前の頭に h を付けると HYBRID に h (根のヒューリスティクスの合間にも呼び口、22 節) を足す (例: h = c7 + h、hd = d + h)
# 頭の w は HYBRID に w (腕の 1 回を当たりの率の比で伸ばす) を足す (例: hw = c7 + h + w、hwd = d + h + w)
def cfg_env(c):
    hyb = BASE["ENOMOTO_MIP_HYBRID"]
    while c and c[0] in "hw":
        hyb += c[0]
        c = c[1:]
    form = c or "c7"
    return dict(BASE, ENOMOTO_MIP_HYBRID=hyb, ENOMOTO_MIP_LCGGAP=GAP[form])
jobs = [(a, int(b), float(c)) for a, b, c in (x.split(":") for x in sys.argv[1].split(","))]
seeds = [int(s) for s in sys.argv[2].split(",")]
cfgs = sys.argv[3].split(",") if len(sys.argv) > 3 else list(GAP)
OUT = D / "res.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for p, th, tl in jobs:
    for seed in seeds:
        for c in cfgs:
            if (p, c, th, seed) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(cfg_env(c), ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
            log = D / "logs" / f"{p}_{c}_T{th}_s{seed}.log"
            t0 = time.time()
            with open(log, "w") as f:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(int(tl)), "--threads", str(th)], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl + 900)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash"}
            res.pop("x", None)
            txt = log.read_text(errors="replace").splitlines()
            fin = [l for l in txt if "LCGGAP metrics final" in l]
            root = [l for l in txt if "root LP dual degeneracy" in l]
            ht = [l for l in txt if l.startswith("MIP: HYBRID t:")]
            lcg = None
            if ht:
                m = re.search(r"LCG (\d+)/(\d+).*secs tree ([\d.]+) .* LCG ([\d.]+)", ht[-1])
                if m:
                    lcg = {"hits": int(m.group(1)), "n": int(m.group(2)), "tree_secs": float(m.group(3)), "lcg_secs": float(m.group(4))}
            closed = any("LCG" in l and "closed" in l.lower() and "closed true" in l for l in txt)
            row = {"problem": p, "cfg": c, "threads": th, "seed": seed, "tl": tl, "result": res, "final": fin[-1:] , "root": root, "lcg": lcg,
                   "lcg_closed_line": closed, "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(p, c, th, seed, res.get("status"), res.get("objective"), res.get("time"), lcg, fin[-1:], flush=True)
print("ALLDONE", flush=True)
