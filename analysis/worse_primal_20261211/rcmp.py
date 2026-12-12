"""7.9 節: 根の LP の同時実行の間も LCG を休ませない試作 (ENOMOTO_MIP_ROOTLCGCORE) の比べ (HEAD5 の依頼)。
python analysis/worse_primal_20261211/rcmp.py <t1|t4> [並べる数]。今の先端 (LCGTKX 既定) で、{既定, p, f, o (ENOMOTO_MIP_ROOTLCGCORE)} × 種 1〜3、上限 120 秒。
ログは logs/rcmp_<問題>_<腕>_<t>_s<種>.log (コミットしない)。結果は res_rcmp.jsonl (4T は LCGTHREAD の root_wait_secs・root_waits も)"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WT = Path(__file__).resolve().parents[2]
D = Path(__file__).resolve().parent
OUT = D / "res_rcmp.jsonl"
TL = 120
ARM = {"def": {}, "p": {"ENOMOTO_MIP_ROOTLCGCORE": "p"}, "f": {"ENOMOTO_MIP_ROOTLCGCORE": "f"}, "o": {"ENOMOTO_MIP_ROOTLCGCORE": "o"}}
PROBS = ("chromaticindex1024-7", "noswot", "bnatt400", "bnatt500")


def one(job):
    p, a, th, sd = job
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=str(sd), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", **ARM[a])
    log = D / "logs" / f"rcmp_{p}_{a}_t{th}_s{sd}.log"
    log.parent.mkdir(exist_ok=True)
    with open(log, "w") as f:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=TL * 3 + 300)
    try:
        res = json.loads(pr.stdout.strip().splitlines()[-1])
    except Exception:
        res = {"status": "error"}
    txt = open(log).read()
    r = {"problem": p, "arm": a, "threads": th, "seed": sd, "status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes")}
    m = re.search(r"^LCGTHREAD: (\{.*\})$", txt, re.M)
    if m:
        try:
            j = json.loads(m.group(1))
            r.update({k: j.get(k) for k in ("lcg_secs", "conflicts", "closed_at", "root_wait_secs", "root_waits")})
        except Exception:
            pass
    pre = re.findall(r"MIP: PRELCG round (\d+): (?:budget .*?conflict learning (\d+) conflicts|closed after .*?(\d+) conflicts)", txt)
    r["prelcg_rounds"] = [(int(a), int(b or c)) for a, b, c in pre]
    m = re.search(r"root LP \S+ \((\d+) iters, ([\d.]+)s\)", txt)
    if m:
        r["root_lp_secs"] = float(m.group(2))
    for pat, key in ((r"ROOTLCG l: in the root LP: (\d+) LCG runs, ([\d.]+)s, closed (\w+)", "rootlcg_l"), (r"closed the gap to the prune limit .*?, ([\d.]+)s\)", "lcg_closed_at")):
        m = re.search(pat, txt)
        if m:
            r[key] = m.groups()
    with open(OUT, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps(r, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    th = sys.argv[1][1:]
    jobs = [(p, a, th, sd) for sd in (1, 2, 3) for p in PROBS for a in ARM]
    with ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 1) as ex:
        list(ex.map(one, jobs))
