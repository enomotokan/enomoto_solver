"""7.8 節: PRELCG の閉じかけを Knuth の見積もりで見分けられるかの診断 (HEAD5 の依頼)。
python analysis/worse_primal_20261211/knuth.py [並べる数]。ENOMOTO_MIP_PRELCG_KNUTH=32 で 1T、上限 300 秒 (潜りの壁時計の分を見込む)。
ログは logs/knuth_<問題>_<設定>_s<種>.log (コミットしない)、PRELCG の KNUTH の行と回の行を res_knuth.jsonl に"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WT = Path(__file__).resolve().parents[2]
D = Path(__file__).resolve().parent
OUT = D / "res_knuth.jsonl"
TL = 300
# (問題, 設定, 種)。chromaticindex1024-7 は LCGTKX=0 で PRELCG が閉じる (種 1)。種を変えて閉じるまでの衝突の揺れを見る
CFG = {"def": {}, "tkx0": {"ENOMOTO_MIP_LCGTKX": "0"}}
JOBS = [("chromaticindex1024-7", c, s) for c in ("tkx0", "def") for s in (1, 2, 3)] + \
       [(p, "def", 1) for p in ("noswot", "bnatt500", "bnatt400", "30n20b8", "markshare_4_0", "neos-1456979", "gen-ip054")]


def one(job):
    p, c, sd = job
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(sd), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_PRELCG_KNUTH="32", **CFG[c])
    log = D / "logs" / f"knuth_{p}_{c}_s{sd}.log"
    log.parent.mkdir(exist_ok=True)
    with open(log, "w") as f:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"],
                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=TL * 3 + 300)
    try:
        res = json.loads(pr.stdout.strip().splitlines()[-1])
    except Exception:
        res = {"status": "error"}
    lines = [l.rstrip() for l in open(log) if re.match(r"MIP: (KNUTH|PRELCG round \d+: (budget|closed))", l)]
    r = {"problem": p, "cfg": c, "seed": sd, "status": res.get("status"), "time": res.get("time"), "lines": lines}
    with open(OUT, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, c, sd, r["status"], r["time"], flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 2) as ex:
        list(ex.map(one, JOBS))
