"""PRELCG の `H` を外す広い比べ (HEAD5 の依頼・利用者の承認、worse_primal_20261211 7.8.2 の続き)。
python analysis/noh_20261212/run.py <組> <t1|t4> [並べる数]
- 組 p69: P58 (analysis/lcggain_20261208/p58.json) と lcgproof の 19 問 (picked.json) の和 × 種 1・2 × 上限 60 秒
- 組 x4: chromaticindex1024-7・bnatt400・bnatt500・noswot × 種 1〜3 × 上限 120 秒
腕は def (今の先端) と noH (ENOMOTO_MIP_PRELCG_NOH=1)。結果は res.jsonl に足す (途中から続けられる)。
2026-12-12 に H なしを既定にし、診断の口 ENOMOTO_MIP_PRELCG_NOH を片付けたので、腕を新しい既定 (noH) と ENOMOTO_MIP_PRELCG=APQJUKH (H) に書き換えた。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[1]
OUT = D / "res.jsonl"
ARM = {"def": {"ENOMOTO_MIP_PRELCG": "APQJUKH"}, "noH": {}}
P58 = json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
P19 = [p["problem"] for p in json.loads((WT / "analysis/lcggain_20261208/picked.json").read_text())["picked"]]
SETS = {
    "p69": (P58 + [p for p in P19 if p not in P58], (1, 2), 60),
    "x4": (["chromaticindex1024-7", "bnatt400", "bnatt500", "noswot"], (1, 2, 3), 120),
}
grp, th = sys.argv[1], sys.argv[2][1:]
par = int(sys.argv[3]) if len(sys.argv) > 3 else 1
probs, seeds, TL = SETS[grp]
# 計測は全部 4615ab3e5 で build した _core を使う (途中の push の merge で HEAD は進むが、計測中は build し直さない)
COMMIT = "4615ab3e5"
done = {(r["set"], r["problem"], r["arm"], r["threads"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()


def run(job):
    p, a, sd = job
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=str(sd), OPENBLAS_NUM_THREADS="1", **ARM[a])
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", th],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL * 3 + 120)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    r = {"set": grp, "problem": p, "arm": a, "threads": th, "seed": sd, "tl": TL,
         "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, "wall": round(time.time() - t0, 1), "commit": COMMIT}
    with open(OUT, "a") as f:
        f.write(json.dumps(r) + "\n")
    print(p, a, th, sd, res.get("status"), res.get("time"), flush=True)


# 同じ問題・種の 2 つの腕を続けて回す (台の揺れを腕の間で揃える)
jobs = [(p, a, sd) for sd in seeds for p in probs for a in ARM if (grp, p, a, th, sd) not in done]
with ThreadPoolExecutor(par) as ex:
    list(ex.map(run, jobs))
