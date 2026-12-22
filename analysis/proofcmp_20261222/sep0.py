"""取り出したノードで毎回カットを分離する腕 (HiGHS の規則、`ENOMOTO_T_MIP_TREE_SEP_RATE=0`) を、既定 (def) と P58 で比べる
(MIPLIB の 58 問、analysis/cbcimpl_20261029/probs.py。版 ec7f03d696、1T・300 秒)。
使い方 (作業木の根から): python3 analysis/proofcmp_20261222/sep0.py [接尾辞 (既定 JCST)]
- 種 1 で全 58 問を解き、そのあと 10 月に毎回分離で遅かった neos5・misc07・mik-250-20-75-4 だけ種 2・3 を足す。
- 腕は def と tsu。最初は s0 (`ENOMOTO_T_MIP_TREE_SEP_RATE=0` だけ) で回したが、分離の手間の予算が先に効いて既定と同じ道筋になる問題があると
  分かったので (GU3W の kasai)、予算も外した tsu に替えた。s0 で済んだ行は腕の名前を s0b (予算あり) にして残す (ログも sep0_*_s0b.log.gz)。
- 同じ問題・同じ種の 2 腕は続けて解き、問題ごとに順を入れ替える。
- 結果は res_sep0_<接尾辞>.jsonl に 1 行ずつ (ノード数・最終の上下界を含む)。同じ (問題, 種, 腕) は飛ばすので、止めても同じコマンドで続きから回る。
- ログは logs/sep0_<問題>_s<種>_<腕>.log.gz。"""
import gzip, json, os, platform, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
(D / "logs").mkdir(exist_ok=True)
TL = 300.0
SUF = sys.argv[1] if len(sys.argv) > 1 else "JCST"
OUT = D / f"res_sep0_{SUF}.jsonl"
# tsu: 毎回分離・予算なし (GU3W の arms_nat.json の n_tsu と同じ 7 つの組)。HiGHS 1.16.1 のノードの分離には時間・手間・ラウンド数・密度の上限がない
ARMS = {"def": {}, "tsu": {"ENOMOTO_T_MIP_TREE_SEP_RATE": "0", "ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC": "1e9", "ENOMOTO_T_MIP_TREE_SEP_LP_FRAC": "0",
                           "ENOMOTO_T_MIP_TREE_SEP_ROUNDS": "1000000", "ENOMOTO_T_MIP_NODE_CUT_ADAPT_DENSITY": "0",
                           "ENOMOTO_T_MIP_HCM_NODE_SEP_FRAC": "1e9", "ENOMOTO_T_MIP_HCM_NODE_SEP_ROUNDS": "1000000"}}
EXTRA = ["neos5", "misc07", "mik-250-20-75-4"]
JOBS = [(p, 1) for p in PROBS] + [(p, s) for s in (2, 3) for p in EXTRA]
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "killed"):
            done.add((r["problem"], r["seed"], r["arm"]))
src = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
host = platform.node()
for i, (p, seed) in enumerate(JOBS):
    order = list(ARMS) if i % 2 == 0 else list(ARMS)[::-1]
    for arm in order:
        if (p, seed, arm) in done:
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), OPENBLAS_NUM_THREADS="1")
        env.update(ARMS[arm])
        log = D / "logs" / f"sep0_{p}_s{seed}_{arm}.log"
        t0 = time.time()
        try:
            with open(log, "w") as f:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(int(TL)), "--threads", "1"], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=TL + 300)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode}
        except subprocess.TimeoutExpired:
            res = {"status": "killed"}
        res.pop("x", None)
        res.pop("trace", None)
        row = {"problem": p, "seed": seed, "arm": arm, "env": ARMS[arm], "tl": TL, "threads": 1, "result": res,
               "wall": round(time.time() - t0, 1), "src": src, "host": SUF, "node": host}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
            fo.write(fi.read())
        log.unlink()
        print(p, seed, arm, res.get("status"), res.get("objective"), res.get("bound"), res.get("nodes"), res.get("time"), flush=True)
print("ALLDONE", flush=True)
