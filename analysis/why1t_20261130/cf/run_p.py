"""why1t 12 節: P (60 秒、1 スレッド、TREEEFF=rpsh) の rcorr の回のうち、木の中の再スタートが起きた回で「再スタートしなかった場合」と比べる。
各回について、(f) 最初の木の中の再スタートの手前で止める (`ENOMOTO_T_MIP_MAX_RESTARTS` = その再スタートの前の回数)、
(l) 2 回以上あれば最後の木の中の再スタートの手前で止める、の 2 つ。基準 (上限なし) も同じ機械で回し直す (1 スレッドだけ。道筋は決定的)。
使い方 (リポジトリの根から): python analysis/why1t_20261130/cf/run_p.py RCORR_LOGDIR [同時の数、既定 2]  → res_p.jsonl、logs/{p}_g0cap{n}_s{s}.log.gz"""
import gzip, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
L = Path(sys.argv[1])
jobs = []
for f in sorted((D.parent / "rcorr").glob("res_s*.jsonl")):
    for l in f.read_text().splitlines():
        r = json.loads(l)
        if r["cfg"] != "g0_t1":
            continue
        t = gzip.open(L / f"{r['problem']}_{r['cfg']}_s{r['seed']}.log.gz", "rt", errors="replace").read()
        idx = []  # 木の中の再スタートの番号 i (restart i)
        lines = t.splitlines()
        for j, line in enumerate(lines):
            if line.startswith("MIP: TREE restart:"):
                for k in range(j + 1, min(j + 6, len(lines))):
                    m = re.match(r"MIP: restart (\d+) \(", lines[k])
                    if m:
                        idx.append(int(m[1])); break
        if not idx:
            continue
        caps = {-1, idx[0] - 1}  # -1 = 上限なし (基準を同じ機械で取り直す: 60 秒の時間切れの回はギャップを比べるので、機械をそろえる)
        if len(idx) >= 2:
            caps.add(idx[-1] - 1)
        for c in sorted(caps):
            jobs.append((r["problem"], r["seed"], c))
OUT = D / "res_p.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
(D / "logs").mkdir(exist_ok=True)
def one(job):
    p, s, c = job
    name = "g0" if c < 0 else f"g0cap{c}"
    mps = WT / ".miplib_cache" / f"{p}.mps"
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_TREE_RESTART_LOG": "1",
                "ENOMOTO_MIP_TREEEFF": "rpsh", **({} if c < 0 else {"ENOMOTO_T_MIP_MAX_RESTARTS": str(c)})})
    t0 = time.time()
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "60", "--threads", "1"],
                        cwd=WT, env=env, capture_output=True, text=True, timeout=360)
    res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
    result = json.loads(res[-1]) if res else {"status": "crash"}
    with gzip.open(D / "logs" / f"{p}_{name}_s{s}.log.gz", "wt") as f:
        f.write(pr.stderr)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": name, "seed": s, "tl": 60, "result": result, "wall": round(time.time() - t0, 1)}) + "\n")
    print(p, name, s, result.get("status"), result.get("time"), flush=True)
todo = [j for j in jobs if (j[0], "g0" if j[2] < 0 else f"g0cap{j[2]}", j[1]) not in done]
print(len(jobs), "jobs,", len(todo), "to do", flush=True)
for pp in sorted({j[0] for j in todo}):
    rb.fetch(pp, WT / ".miplib_cache")
with ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 2) as ex:
    list(ex.map(one, todo))
