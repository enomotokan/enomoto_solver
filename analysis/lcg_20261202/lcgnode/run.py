"""試作 ENOMOTO_MIP_LCGNODE (analysis/lcg_20261202 28 節) の段 0・2 の比べ: python run.py 問題:秒,... 種,... [設定,...]
設定: def (今の既定の LCGBANK)、n (LCGNODE=nlq、取り分の LCG をノードの下だけで回す)、b (LCGNODE=blq、ノードの下で回して決着で早く終われば
残りを根からの探索役へ)、nc・nv (n に cube の形の案 a・案 b を足したもの)。`l`・`q` は診断の行だけで道筋は変えない。1 スレッド。
ENOMOTO_MIP_LOG つきで解き、ログは logs/ (gzip、コミットしない)。結果は res.jsonl、ノードの下の LCG の 1 回ごとの記録 (特徴と結果) は
rec.jsonl に (同じ (問題, 設定, 種) は飛ばす)。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
(D / "logs").mkdir(exist_ok=True)
CFG = {"def": {}, "n": {"ENOMOTO_MIP_LCGNODE": "nlq"}, "b": {"ENOMOTO_MIP_LCGNODE": "blq"},
       "nc": {"ENOMOTO_MIP_LCGNODE": "nclq"}, "nv": {"ENOMOTO_MIP_LCGNODE": "nvlq"}}
jobs = [(a, float(c)) for a, c in (x.split(":") for x in sys.argv[1].split(","))]
seeds = [int(s) for s in sys.argv[2].split(",")]
cfgs = sys.argv[3].split(",") if len(sys.argv) > 3 else list(CFG)
OUT, REC = D / "res.jsonl", D / "rec.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        done.add((r["problem"], r["cfg"], r["seed"]))
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
NUM = re.compile(r"([a-z_0-9]+) (-?[0-9.]+(?:e-?[0-9]+)?|-)(?=[ ,]|$)")


def parse(line):
    """`MIP: LCGNODE: depth 3 plunge 1 free_int 10/20 ... -> pruned (core 4), hit true, fixes 0, ...` を辞書に"""
    head, _, tail = line.partition(" -> ")
    r = {}
    for k, v in NUM.findall(head.split("LCGNODE:", 1)[1]):
        r[k] = None if v == "-" else float(v)
    m = re.search(r"free_int (\d+)/(\d+)", head)
    if m:
        r["free_int"], r["n_int"] = int(m.group(1)), int(m.group(2))
    r["result"] = tail.split(",")[0].strip()
    r["pruned"] = tail.startswith("pruned")
    r["hit"] = "hit true" in tail
    m = re.search(r"fixes (\d+)", tail)
    r["fixes"] = int(m.group(1)) if m else 0
    m = re.search(r"learned (\d+), conflicts (\d+), ([0-9.]+)s \(([0-9.]+)s\)", tail)
    if m:
        r["learned"], r["conflicts"], r["secs"], r["at"] = int(m.group(1)), int(m.group(2)), float(m.group(3)), float(m.group(4))
    m = re.search(r"z (Some\(([-0-9.e]+)\)|None) -> (Some\(([-0-9.e]+)\)|None)", tail)
    if m:
        r["z0"] = float(m.group(2)) if m.group(2) else None
        r["z1"] = float(m.group(4)) if m.group(4) else None
    return r


for p, tl in jobs:
    for seed in seeds:
        for c in cfgs:
            if (p, c, seed) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFG[c], ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_LOG="1")
            log = D / "logs" / f"{p}_{c}_s{seed}.log"
            t0 = time.time()
            with open(log, "w") as f:
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                                     "--time-limit", str(int(tl)), "--threads", "1"], cwd=WT, env=env, stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl + 900)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash"}
            res.pop("x", None)
            txt = log.read_text(errors="replace").splitlines()
            bank = [l for l in txt if "MIP: LCGBANK:" in l]
            node = [l for l in txt if "MIP: LCGNODE:" in l]
            queue = [l for l in txt if "MIP: LCGNODE queue:" in l]
            totals = [l for l in txt if "MIP: LCGNODE totals:" in l]
            with open(REC, "a") as f:
                for i, l in enumerate(node):
                    r = parse(l)
                    r.update(problem=p, cfg=c, seed=seed, i=i)
                    f.write(json.dumps(r) + "\n")
            row = {"problem": p, "cfg": c, "seed": seed, "tl": tl, "result": res, "bank_n": len(bank), "bank_last": bank[-1:], "node_n": len(node),
                   "node_pruned": sum("-> pruned" in l for l in node), "queue_last": queue[-1:], "totals": totals[-1:],
                   "closed": any("MIP: LCG: Closed" in l for l in txt), "wall": round(time.time() - t0, 1), "commit": commit}
            with open(OUT, "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(log, "rb") as fi, gzip.open(str(log) + ".gz", "wb") as fo:
                fo.write(fi.read())
            log.unlink()
            print(p, c, seed, res.get("status"), res.get("objective"), res.get("time"), len(bank), len(node), row["node_pruned"], flush=True)
print("ALLDONE", flush=True)
