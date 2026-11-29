"""研磨を前の研磨の最適基底から温める試作 POLISH_REUSE=b の確かめ (16 節、verify_ipm.py の写し): python verify_reuse.py [分担 K 分担の数 N] → res_reuse[_sK].jsonl に足す。
- 設定 (どれも POLISH_STATS=v):
  - def = 今の既定 (POLISH_PRESOLVE=1 + OVERRUN240=p + POLISH_BG=i + POLISH_IPM=i)。
  - B = def + POLISH_REUSE=b。
- 120 秒: 6 問 × 2・4・8 スレッド (縮む型の thor50dday・neos-873061 の 2T で、裏の研磨が長くなる害も見る)。
- 600 秒: snp-02-004-104 × 2・4・8 スレッド。
- 種 1。外から上限 + 300 秒で止める。同じ (問題, スレッド, 上限) の def と B は、同じ分担 (同じ機械)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D_ = Path(__file__).resolve().parent
WT = D_.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = ["neos-5114902-kasavu", "neos-5049753-cuanza", "neos-873061", "thor50dday", "dano3_5", "snp-02-004-104"]
B = {"ENOMOTO_MIP_POLISH_STATS": "v"}
CFGS = {"def": B, "B": {**B, "ENOMOTO_MIP_POLISH_REUSE": "b"}}
JOBS = []
for p in PROBS:
    for th in (2, 4, 8):
        for c in CFGS:
            JOBS.append((p, c, th, 120))
for th in (2, 4, 8):
    for c in CFGS:
        JOBS.append(("snp-02-004-104", c, th, 600))
K, N = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, 1)
# 同じ (問題, スレッド, 上限) の def と B は、同じ分担 (同じ機械) で続けて解く (機械の速さの違いが比べに混ざらないように)。
groups = {}
for j in JOBS:
    groups.setdefault((j[0], j[2], j[3]), []).append(j)
load = [0.0] * N; mine = []
for g in sorted(groups.values(), key=lambda g: -g[0][3]):
    i = min(range(N), key=lambda i: load[i]); load[i] += sum(j[3] + 20 for j in g)
    if i == K: mine += g
OUT = D_ / (f"res_reuse_s{K}.jsonl" if N > 1 else "res_reuse.jsonl")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["threads"], r["tl"]))
print(f"仕事 {len(JOBS)} 回、分担 {K}/{N}: {len(mine)} 回、見積り {load[K] / 3600:.1f} 時間", flush=True)
for p, c, th, tl in mine:
    if (p, c, th, tl) in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1", **CFGS[c]})
    t0 = time.time()
    pol = []
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 300)
        res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        result = json.loads(res[-1]) if res else {"status": "crash"}
        pol = [l for l in pr.stderr.splitlines() if "POLISH" in l][-10:]
    except subprocess.TimeoutExpired:
        result = {"status": "killed"}
    row = {"problem": p, "cfg": c, "threads": th, "tl": tl, "wall": round(time.time() - t0, 1), "result": result, **({"polish": pol} if pol else {})}
    with open(OUT, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, c, th, tl, result.get("status"), result.get("time"), result.get("objective"), row["wall"], flush=True)
