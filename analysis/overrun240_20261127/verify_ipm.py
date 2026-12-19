"""内点法の研磨 POLISH_IPM=i の確かめ (13 節、verify_drw.py の写し): python verify_ipm.py [分担 K 分担の数 N] → res_ipm[_sK].jsonl に足す (途中から再開できる)。
6 問 × 上限 120・600 秒 × スレッド × 設定、種 1。外から上限 + 300 秒で止める。stderr の研磨の行 (POLISH_*) を取っておく。
- 設定 (どれも POLISH_STATS=v):
  - def = 新しい既定 (14 節: POLISH_PRESOLVE=1 + OVERRUN240=p + POLISH_BG=i)。
  - I = def + POLISH_IPM=i。
    - 1 スレッド: 前処理つきの単体法を反復の上限 polish_iter_cap つきで解き、上限に当たったら内点法だけ (クロスオーバー・仕上げなし)。
    - 2 スレッド以上: 内点法と今の研磨を同時に解く。
- 120 秒は 1・2・4・8 スレッド、600 秒は 1・4 スレッド。
- 分担: 仕事の並びを N 個に分け、K 番目だけを回す (重い順に配る)。同じ (問題, スレッド, 上限) の def と I は同じ分担。"""
import json, os, subprocess, sys, time
from pathlib import Path
D_ = Path(__file__).resolve().parent
WT = D_.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = ["neos-5114902-kasavu", "neos-5049753-cuanza", "neos-873061", "thor50dday", "dano3_5", "snp-02-004-104"]
B = {"ENOMOTO_MIP_POLISH_STATS": "v"}
CFGS = {"def": B, "I": {**B, "ENOMOTO_MIP_POLISH_IPM": "i"}}
JOBS = []
for tl, ths in ((120, (1, 2, 4, 8)), (600, (1, 4))):
    for p in PROBS:
        for th in ths:
            for c in CFGS:
                JOBS.append((p, c, th, tl))
K, N = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (0, 1)
# 同じ (問題, スレッド, 上限) の def と I は、同じ分担 (同じ機械) で続けて解く (機械の速さの違いが比べに混ざらないように)。
# 最初の分担 (res_ipm_s*.jsonl、13.4 節) は def と I が別の分担に分かれていたので、2 回目は res_ipm2_s*.jsonl に書く
groups = {}
for j in JOBS:
    groups.setdefault((j[0], j[2], j[3]), []).append(j)
load = [0.0] * N; mine = []
for g in sorted(groups.values(), key=lambda g: -g[0][3]):
    i = min(range(N), key=lambda i: load[i]); load[i] += sum(j[3] + 20 for j in g)
    if i == K: mine += g
OUT = D_ / (f"res_ipm2_s{K}.jsonl" if N > 1 else "res_ipm2.jsonl")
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
