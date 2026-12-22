"""NODESEPCAP: どの問題がノードの分離の行数の上限に当たるかの数え (HEAD5 の依頼 2026-12-22、README.md)。
既定 (ENOMOTO_ の環境変数なし)・1T・種 1・60 秒で、P58 と追加の問題を回し、次の 2 行を拾う。
- `MIP: NODESEP stages` (詳しい出力 `ENOMOTO_MIP_LOG` で出る): 呼ばれた回、上限で飛ばした回、上限の本数、加えた回
- `MIP: NODESEPCAP` (`ENOMOTO_MIP_NODESEPCAP=t`、診断だけで既定の動きは変えない): 最初のノードの LP の行数 (根の終わり)、行の最大
highspy は使わない (自前の MPS の読み込み `PyModel.read_mps` で解く)。
    python3 analysis/nodesepcap_20261222/capcount.py        → capcount.jsonl (同じ問題の行があれば飛ばす)
"""
import gzip, json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs as _p58  # noqa: E402

EXTRA = ["pg", "nexp-150-20-8-5", "n5-3", "beasleyC3", "unitcal_7", "sct2", "csched008", "seymour1"]
PROBS = list(_p58.PROBS) + [p for p in EXTRA if p not in _p58.PROBS]
TL = 60
OUT = D / "capcount.jsonl"
# 自前のソルバーだけで解く子 (highspy なし)
CHILD = r"""
import gzip, json, sys, time
from enomoto_solver import _core
p, tl = sys.argv[1], float(sys.argv[2])
m = _core.PyModel()
with (gzip.open if p.endswith(".gz") else open)(p, "rt", encoding="latin-1") as fh:
    m.read_mps(fh.read())
t = time.perf_counter()
r = m.solve(None, False, tl, None, None, 1)
print(json.dumps({"status": r["status"], "objective": r["objective"], "bound": r["best_bound"], "nodes": r["nodes"], "time": time.perf_counter() - t}))
"""

done = set()
if OUT.exists():
    done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines() if l.strip()}
for p in PROBS:
    if p in done:
        continue
    try:
        mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        print(p, "fetch_error", e, flush=True)
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_NODESEPCAP": "t"})
    pr = subprocess.run([sys.executable, "-c", CHILD, str(mps), str(TL)], cwd="/", env=env, capture_output=True, text=True, timeout=TL + 300)
    try:
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "returncode": pr.returncode}
    err = pr.stderr.splitlines()
    # 主の求解の最後の行 (サブ MIP の行は出ない。根の再スタートで求解が分かれたら最後のもの)
    st = [l for l in err if l.startswith("MIP: NODESEP stages:")]
    nsc = [l for l in err if l.startswith("MIP: NODESEPCAP (thread")]
    row = {"problem": p, "result": res}
    if st:
        m = re.search(r"calls (\d+), skipped by the LP row cap (\d+) \(cap (\d+)\), separated (\d+), no candidates (\d+), none chosen (\d+), added (\d+)", st[-1])
        row["stages"] = [int(x) for x in m.groups()] if m else st[-1][:300]
        row["n_stage_lines"] = len(st)
    if nsc:
        m = re.search(r"orig rows (\d+) cap (\S+) max rows (\d+) final rows (\d+)", nsc[-1])
        tr = re.search(r"trace \(nodes:rows LPsecs/iters sepsecs\) \[(.*)\]", nsc[-1])
        first = re.match(r"(\d+):(\d+)", tr.group(1)) if tr and tr.group(1) else None
        row["orig_rows"], row["max_rows"], row["final_rows"] = int(m.group(1)), int(m.group(3)), int(m.group(4))
        row["first_node_rows"] = int(first.group(2)) if first else None
    with OUT.open("a") as f:
        f.write(json.dumps(row) + "\n")
    print(p, res.get("status"), round(res.get("time") or 0, 1), row.get("stages"), row.get("first_node_rows"), flush=True)
