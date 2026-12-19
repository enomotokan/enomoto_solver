"""why1t 12 節 (利用者の判断 (ロ)): 固定の少ない木の中の再スタートが得になる場合とならない場合を、「再スタートしなかった場合」と比べる。
道筋は決定的なので、`ENOMOTO_T_MIP_MAX_RESTARTS` (既存の再スタートの回数の上限) を、狙う再スタートの前までの回数にすると、
その判定の時点まで同じ道で、そこから「再スタートしない」形になる (cap = c)。cap なしは同じ設定のままの基準 (base)。
1 スレッド。`ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_TREE_RESTART_LOG=1`。
使い方 (リポジトリの根から): python analysis/why1t_20261130/cf/run.py K N [同時の数、既定 2]  → res_sK.jsonl、logs/{problem}_{name}_s{seed}.log.gz (コミットしない)
分担は (問題, 種) ごと: 同じ (問題, 種) の全部の形を同じ機械で (JOBS を (問題, 種) で束ねて K::N)。"""
import gzip, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
R = {"ENOMOTO_MIP_RESTORE_MAP": "0", "ENOMOTO_MIP_HL2_D2": "0"}
G0 = {"ENOMOTO_MIP_TREEEFF": "rpsh"}
def cap(n):
    return {"ENOMOTO_T_MIP_MAX_RESTARTS": str(n)}
# (問題, 種, 名前, 環境変数, 時間制限)
JOBS = []
for s, n in ((1, 1), (2, 1), (5, 1), (6, 1), (10, 1)):          # pg5_34 def: 2 回目以降の再スタートを止める (base は def)
    JOBS += [("pg5_34", s, "def", {}, 1200), ("pg5_34", s, f"def_cap{n}", cap(n), 1200)]
for s in (3, 4, 7):                                              # pg5_34 def: 最初の固定 0 本の再スタートを止める
    JOBS += [("pg5_34", s, "def", {}, 1200), ("pg5_34", s, "def_cap0", cap(0), 1200)]
for s in (7, 8):                                                 # pg5_34 R: 2 回目以降を止める
    JOBS += [("pg5_34", s, "R", R, 1200), ("pg5_34", s, "R_cap1", {**R, **cap(1)}, 1200)]
for s in (1, 2, 3):                                              # kasai def: 固定 0 本の再スタート (救い) を止める
    JOBS += [("neos-3627168-kasai", s, "def", {}, 600), ("neos-3627168-kasai", s, "def_cap0", cap(0), 600)]
JOBS += [("swath3", 2, "def", {}, 600), ("swath3", 2, "def_cap0", cap(0), 600)]   # swath3 def 種 2: 固定 1 本の再スタートを止める
for s in (1, 2, 3):                                              # 30n20b8: g を外すと固定 0 本の再スタートが起きる (t1primal)。まず基準
    JOBS += [("30n20b8", s, "g0", G0, 600), ("30n20b8", s, "g0_cap0", {**G0, **cap(0)}, 600)]
groups = {}
for j in JOBS:
    groups.setdefault((j[0], j[1]), []).append(j)
keys = list(groups)
K, N = int(sys.argv[1]), int(sys.argv[2])
mine = [j for kk in keys[K::N] for j in groups[kk]]
OUT = D / f"res_s{K}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
(D / "logs").mkdir(exist_ok=True)
def one(job):
    p, s, name, extra, tl = job
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_TREE_RESTART_LOG": "1", **extra})
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 300)
        res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        result = json.loads(res[-1]) if res else {"status": "crash"}
        err = pr.stderr
    except subprocess.TimeoutExpired:
        result, err = {"status": "hang"}, ""
    with gzip.open(D / "logs" / f"{p}_{name}_s{s}.log.gz", "wt") as f:
        f.write(err)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": name, "seed": s, "tl": tl, "result": result, "wall": round(time.time() - t0, 1), "shard": K}) + "\n")
    print(p, name, s, result.get("status"), result.get("time"), result.get("nodes"), flush=True)
for pp in sorted({j[0] for j in mine}):
    rb.fetch(pp, WT / ".miplib_cache")
PAR = int(sys.argv[3]) if len(sys.argv) > 3 else 2
with ThreadPoolExecutor(PAR) as ex:
    list(ex.map(one, [j for j in mine if (j[0], j[2], j[1]) not in done]))
