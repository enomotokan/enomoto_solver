"""PRELCG と PRECHAIN (FJ・Local-MIP を前処理と並べる) を組む試作の比べ (2026-12-06)。

使い方 (リポジトリの根から): python analysis/prelcg_fj_20261206/run.py  (res.jsonl に足す。済んだ回は飛ばす)
- 組 A: chromaticindex512-7・bnatt400・bnatt500・supportcase22・cryptanalysiskb128n5obj16 × 1T・4T、種 1、600 秒
- 組 B (損の見張り): mzzv42z・neos17・qiu・swath1 × 1T・4T、種 1、300 秒
腕: def (既定)、P (ENOMOTO_MIP_PRELCG=1)、C (ENOMOTO_MIP_PRECHAIN=ebi、前の PRECHAIN の e。1T では何もしない)、
    PC (両方 + 受け渡し: ENOMOTO_MIP_PRELCG=1 ENOMOTO_MIP_PRECHAIN=ebiL)。ほかの ENOMOTO_ は外す。ソルバーは同時に 1 つ。
ログ (ENOMOTO_MIP_LOG) は /home/user/nosolwork/pfj_logs に gzip で置き (コミットしない)、受け渡しの行を res.jsonl の "log" に抜き出す。
"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
ARMS = {"def": {}, "P": {"ENOMOTO_MIP_PRELCG": "1"}, "C": {"ENOMOTO_MIP_PRECHAIN": "ebi"}, "PC": {"ENOMOTO_MIP_PRELCG": "1", "ENOMOTO_MIP_PRECHAIN": "ebiL"}}
A = ["chromaticindex512-7", "bnatt400", "bnatt500", "supportcase22", "cryptanalysiskb128n5obj16"]
B = ["mzzv42z", "neos17", "qiu", "swath1"]
JOBS = [(p, th, a, 600) for p in A for th in (1, 4) for a in ARMS] + [(p, th, a, 300) for p in B for th in (1, 4) for a in ARMS]
if len(sys.argv) > 1:
    JOBS = [j for j in JOBS if j[0] in sys.argv[1:]]
OUT = D / "res.jsonl"
LOGS = Path("/home/user/nosolwork/pfj_logs"); LOGS.mkdir(parents=True, exist_ok=True)
done = {(r["problem"], r["threads"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
HEAD = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
PAT = re.compile(r"PRECHAIN L|PRECHAIN summary|PRELCG round|PRELCG: carried|PRELCG: the solution|PRELCG: not carried|PRELCG: closed|LP probing: tried|PRECHAIN: started")


def pick(lines):
    keep = [l.strip()[:400] for l in lines if PAT.search(l)]
    # PRELCG の回が多いときは最初の 4 回と最後の 2 回だけ
    rounds = [i for i, l in enumerate(keep) if "PRELCG round" in l]
    if len(rounds) > 6:
        drop = set(rounds[4:-2])
        keep = [l for i, l in enumerate(keep) if i not in drop] + [f"(PRELCG の回 {len(rounds)} 回のうち {len(drop)} 回を略)"]
    return keep


for p, th, arm, tl in JOBS:
    if (p, th, arm) in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    env.update(ARMS[arm])
    logf = LOGS / f"{p}_t{th}_{arm}.log"
    t0 = time.time()
    with open(logf, "w") as lf:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=lf, text=True)
        try:
            out, _ = pr.communicate(timeout=tl + 300)
        except subprocess.TimeoutExpired:
            pr.kill(); out, _ = pr.communicate()
        lf.write(out)
    try:
        res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "returncode": pr.returncode}
    res.pop("trace", None)
    lines = open(logf, errors="replace").read().splitlines()
    log = pick(lines)
    with open(logf, "rb") as f, gzip.open(str(logf) + ".gz", "wb") as g:
        g.write(f.read())
    logf.unlink()
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "threads": th, "arm": arm, "tl": tl, "result": res, "wall": round(time.time() - t0, 1), "head": HEAD,
                            "at": time.strftime("%m-%d %H:%M:%S"), "log": log}, ensure_ascii=False) + "\n")
    print(p, th, arm, res.get("status"), res.get("objective"), res.get("time"), res.get("first_solution_time"), flush=True)
