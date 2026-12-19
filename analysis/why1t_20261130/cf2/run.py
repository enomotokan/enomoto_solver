"""why1t 13 節 (利用者の判断 (i)): 2 回目以降の木の中の再スタートの例を増やす。版 d26849728 以降 (ALNS=1bi・NRA_K2Y が既定)。
1 スレッド・600 秒・既定、`ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_TREE_RESTART_LOG=1`。
段 1: 問題 × 種 1〜4 の基準 (名前 def)。段 2: 基準で木の中の再スタートが 2 回以上起きた回について、2 回目以降の木の中の再スタートごとに、
その手前で止める形 (`ENOMOTO_T_MIP_MAX_RESTARTS` = その再スタートの前の回数、名前 def_cap{n}) を同じ機械で回す。
問題は rcorr (P 60 秒) で木の中の再スタートが起きた 13 問と、pg5_34・swath3・kasai。
分担は問題ごと (同じ問題の全部の回が同じ機械)。
使い方 (リポジトリの根から): python analysis/why1t_20261130/cf2/run.py K N [同時の数、既定 2]  → res_sK.jsonl、logs/ (コミットしない。終われば logs_sK.tar.gz)"""
import gzip, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = ["pg5_34", "swath3", "neos-3627168-kasai", "supportcase26", "bppc4-08", "mas74", "mas76", "mc11", "neos-911970", "neos5",
         "noswot", "ran14x18-disj-8", "roll3000", "timtab1", "swath1", "10teams"]
SEEDS = (1, 2, 3, 4)
TL = 600
K, N = int(sys.argv[1]), int(sys.argv[2])
PAR = int(sys.argv[3]) if len(sys.argv) > 3 else 2
mine = PROBS[K::N]
OUT = D / f"res_s{K}.jsonl"
(D / "logs").mkdir(exist_ok=True)


def done_set():
    s = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            if l.strip():
                r = json.loads(l); s.add((r["problem"], r["cfg"], r["seed"]))
    return s


def one(job):
    p, s, name, cap = job
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_TREE_RESTART_LOG": "1"})
    if cap is not None:
        env["ENOMOTO_T_MIP_MAX_RESTARTS"] = str(cap)
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
        res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
        result = json.loads(res[-1]) if res else {"status": "crash"}
        err = pr.stderr
    except subprocess.TimeoutExpired:
        result, err = {"status": "hang"}, ""
    with gzip.open(D / "logs" / f"{p}_{name}_s{s}.log.gz", "wt") as f:
        f.write(err)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": name, "seed": s, "tl": TL, "result": result, "wall": round(time.time() - t0, 1), "shard": K}) + "\n")
    print(p, name, s, result.get("status"), result.get("time"), result.get("nodes"), flush=True)


def tree_idx(p, s):
    """基準のログの木の中の再スタートの番号 (restart i の i) の並び"""
    t = gzip.open(D / "logs" / f"{p}_def_s{s}.log.gz", "rt", errors="replace").read().splitlines()
    idx = []
    for j, line in enumerate(t):
        if line.startswith("MIP: TREE restart:"):
            for k in range(j + 1, min(j + 6, len(t))):
                m = re.match(r"MIP: restart (\d+) \(", t[k])
                if m:
                    idx.append(int(m[1])); break
    return idx


for p in mine:
    rb.fetch(p, WT / ".miplib_cache")
done = done_set()
with ThreadPoolExecutor(PAR) as ex:  # 段 1
    list(ex.map(one, [(p, s, "def", None) for p in mine for s in SEEDS if (p, "def", s) not in done]))
jobs = []
for p in mine:  # 段 2
    for s in SEEDS:
        idx = tree_idx(p, s)
        for i in idx[1:]:
            jobs.append((p, s, f"def_cap{i - 1}", i - 1))
done = done_set()
print("段 2:", len(jobs), "回", flush=True)
with ThreadPoolExecutor(PAR) as ex:
    list(ex.map(one, [j for j in jobs if (j[0], j[2], j[1]) not in done]))
