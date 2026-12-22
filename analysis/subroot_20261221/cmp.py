"""試作 ENOMOTO_MIP_SUBROOT (根の sub-MIP の根の処理を本体と同じ強さにする、README.md) を既定と並べる (600 秒・種 1、同じ台で 3 腕を続けて解く)。
使い方 (リポジトリの根から): python3 analysis/subroot_20261221/cmp.py <組> [秒 (既定 600)] [スレッド数 (既定 1)] [範囲 lo:hi] [出力の接尾辞] [腕 (既定 def,r,rl)]
- 組: `gap` (gapsplit で HiGHS が根の sub-MIP で最適値を見つけ、解き切った 27 問)、`slow` (前の SUBOUTER で遅かった 5 問)、`all` (両方の 32 問)、
  `p58` (analysis/cbcimpl_20261029/probs.py の 58 問)。
- 腕は def (既定)・r (`ENOMOTO_MIP_SUBROOT=r`)・rl (`ENOMOTO_MIP_SUBROOT=rl`)。問題ごとに順を回す。
- 結果は res_<組>_t<スレッド数><接尾辞>.jsonl に 1 行ずつ (同じ (問題, 腕) は飛ばすので、止めても同じコマンドで続きから回る)。
  行には MIP-INC の推移 (最後の 30 点) も入れる。ログは logs/ (gzip、コミットしない)。"""
import gzip, json, os, platform, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
(D / "logs").mkdir(exist_ok=True)
GAP = ("air03 dano3_3 dano3_5 dcmulti exp-1-500-5-5 gr4x6 h80x6320d khb05250 mushroom-best neos-1171448 neos-2978193-inde neos-3381206-awhea "
       "neos-3627168-kasai neos-4413714-turia neos-860300 neos-933966 neos17 neos5 nursesched-sprint02 nw04 p0201 p200x1188c physiciansched6-2 "
       "qnet1 satellites2-60-fs sct2 sp150x300d").split()
SLOW = ["10teams", "misc07", "noswot", "timtab1", "neos-911970"]
SET = sys.argv[1]
if SET == "p58":
    sys.path.insert(0, str(WT / "analysis" / "cbcimpl_20261029"))
    from probs import PROBS as P58  # noqa: E402
PROBS = {"gap": GAP, "slow": SLOW, "all": GAP + SLOW, "p58": P58 if SET == "p58" else []}[SET]
TL = float(sys.argv[2]) if len(sys.argv) > 2 else 600.0
TH = int(sys.argv[3]) if len(sys.argv) > 3 else 1
LO, HI = (int(v) for v in sys.argv[4].split(":")) if len(sys.argv) > 4 else (0, len(PROBS))
SUF = sys.argv[5] if len(sys.argv) > 5 else ""
SEED = 1
ARMS = {"def": {}, "r": {"ENOMOTO_MIP_SUBROOT": "r"}, "rl": {"ENOMOTO_MIP_SUBROOT": "rl"}}
if len(sys.argv) > 6:  # 腕を絞る (例: def,r)
    ARMS = {a: ARMS[a] for a in sys.argv[6].split(",")}
OUT = D / f"res_{SET}_t{TH}{SUF}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") != "crash":
            done.add((r["problem"], r["arm"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for i, p in enumerate(PROBS):
    if i < LO or i >= HI:
        continue
    names = list(ARMS)
    k = i % len(names)
    order = names[k:] + names[:k]
    mps = rb.fetch(p, WT / ".miplib_cache")
    for a in order:
        if (p, a) in done:
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS=str(TH), ENOMOTO_T_MIP_SEED=str(SEED), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_TRACE_INC="1", **ARMS[a])
        log = D / "logs" / f"{SET}_{p}_{a}_t{TH}.log"
        t0 = time.time()
        with open(log, "w") as f:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(int(TL)), "--threads", str(TH)],
                                cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True)
        js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode}
        res.pop("x", None); res.pop("trace", None)
        inc = [l.split()[1:3] for l in open(log) if l.startswith("MIP-INC")]
        row = {"problem": p, "arm": a, "seed": SEED, "threads": TH, "tl": TL, "result": res, "inc": [(float(t), float(z)) for t, z in inc][-30:],
               "wall": round(time.time() - t0, 1), "commit": commit, "host": platform.node()}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
            fo.write(fi.read())
        log.unlink()
        print(p, a, res.get("status"), res.get("objective"), res.get("time"), flush=True)
print("ALLDONE", flush=True)
