"""部分問題の前処理の効き目を測る (段 1、analysis/subprob_20261204):
1. 各問題を 1 スレッド・DUMP_TL 秒で解き、診断 `ENOMOTO_MIP_SUBPROB_DUMP` で深さ 3・8・15・25 に初めて来たノードの部分問題を sub/ に書き出す。
2. 各部分問題を、同じ打ち切り値 (書き出したときの刈り込みの上限、`ENOMOTO_MIP_CUTOFF`) で 2 通りに解く (1 スレッド、SUB_TL 秒):
   - node: `ENOMOTO_MIP_NO_PRESOLVE=1` (前処理なし。元の問題の大きさのまま、ノードとして解く形に近い)
   - pre: 既定 (前処理をかけてサブ MIP として解く)
   前処理の縮みはログの `MIP: presolve: rows A -> B, free columns C -> D, nonzeros E -> F` (最初の行)、前処理の秒は `Presolve: ... (t s)`、
   含意は probing の行の `implications`、クリークは `CUTMIX clique edges total` から取る。
python run.py → res.jsonl (1 行 = 1 つの部分問題の 1 通り)。途中から再開できる。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = ["mas76", "neos-911970", "markshare_4_0", "roll3000", "qiu", "binkar10_1", "30n20b8"]
DUMP_TL, SUB_TL = 20, 120
OUT = D / "res.jsonl"
(D / "sub").mkdir(exist_ok=True)
(D / "logs").mkdir(exist_ok=True)
done = {(r["file"], r["how"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()


def base_env(th=1):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    return e


def solve(mps, env, tl):
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 600)
    try:
        res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash"}
    return res, r.stderr


for p in PROBS:
    jl = D / "sub" / f"{p}.jsonl"
    if not jl.exists():
        mps = rb.fetch(p, WT / ".miplib_cache")
        env = base_env()
        env.update(ENOMOTO_MIP_SUBPROB_DUMP=str(D / "sub" / p))
        res, err = solve(mps, env, DUMP_TL)
        (D / "logs" / f"{p}_dump.log").write_text(err)
        print(p, "dump", res.get("status"), res.get("time"), flush=True)
    if not jl.exists():
        continue
    for meta in map(json.loads, jl.read_text().splitlines()):
        f = meta["file"]
        for how in ("node", "pre"):
            if (f, how) in done:
                continue
            env = base_env()
            if meta["cutoff"] is not None:
                env["ENOMOTO_MIP_CUTOFF"] = repr(meta["cutoff"])
            if how == "node":
                env["ENOMOTO_MIP_NO_PRESOLVE"] = "1"
            t0 = time.time()
            res, err = solve(f, env, SUB_TL)
            name = Path(f).stem
            (D / "logs" / f"{name}_{how}.log").write_text(err)
            pr = re.search(r"MIP: presolve: rows (\d+) -> (\d+), free columns (\d+) -> (\d+), nonzeros (\d+) -> (\d+)", err)
            pt = [float(x) for x in re.findall(r"^Presolve: .*\(([\d.]+)s\)", err, re.M)]
            imp = re.search(r"MIP: probing: .*?, (\d+) fixed, (\d+) bounds tightened, (\d+) implications", err)
            clq = re.search(r"CUTMIX clique edges total (\d+)", err)
            row = dict(meta, problem=p, how=how, result=res, wall=round(time.time() - t0, 1),
                       pre_rows=[int(pr.group(1)), int(pr.group(2))] if pr else None, pre_free=[int(pr.group(3)), int(pr.group(4))] if pr else None,
                       pre_nnz=[int(pr.group(5)), int(pr.group(6))] if pr else None, pre_secs=pt[0] if pt else None,
                       probe=[int(imp.group(1)), int(imp.group(2)), int(imp.group(3))] if imp else None, clique_edges=int(clq.group(1)) if clq else None)
            with open(OUT, "a") as fh:
                fh.write(json.dumps(row) + "\n")
            print(name, how, res.get("status"), res.get("time"), res.get("nodes"), row["pre_rows"], row["pre_free"], row["pre_nnz"], row["pre_secs"], flush=True)
print("all-done")
