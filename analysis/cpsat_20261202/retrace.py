"""当方の履歴 (`MIP-INC`) を直した版で、段階 1 で履歴が最後の目的値と合わずに PI・最初の解から外した当方の回を取り直す。
python retrace.py → res_retrace.jsonl (summ.py は res_s*.jsonl・res_fix.jsonl の後に読み、同じ組を置き換える)。
外した組は summ.py の trace_ok と同じ判定で res_s*.jsonl から選ぶ。CP-SAT の回は取り直さない (元の台の結果を使う)。
段階 1 の版 (2a92d9b25) の既定にそろえるため `ENOMOTO_MIP_DLSTRICT=0` で解く (ae0653ea5 で既定 1 になった。lectsched-5-obj の 4T では
`e` で解が返らなくなる。README の 6 節)。"""
import glob, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
OUT = D / "res_retrace.jsonl"


def trace_ok(res):
    tr = res.get("trace") or []
    z = res.get("objective")
    if not tr:
        return not isinstance(z, (int, float))
    return isinstance(z, (int, float)) and abs(z - tr[-1][1]) <= 1e-6 * max(1.0, abs(z))


done = set()
if OUT.exists():
    done = {(r["problem"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())}
todo = []
for g in sorted(glob.glob(str(D / "res_s*.jsonl"))):
    for l in open(g, encoding="utf-8"):
        r = json.loads(l)
        if r["solver"] == "ours" and not trace_ok(r["result"]) and (r["problem"], r["threads"]) not in done:
            todo.append(r)
print(len(todo), "回", sorted({(r["problem"], r["threads"]) for r in todo}), flush=True)
for r in todo:
    mps = WT / ".miplib_cache" / f"{r['problem']}.mps"
    t0 = time.time()
    p = subprocess.run([sys.executable, str(D / "worker.py"), "ours", str(mps), str(r["tl"]), str(r["threads"]), str(r["seed"])], cwd=WT,
                       capture_output=True, text=True, env=dict(os.environ, CPSAT_OURS_ENV="ENOMOTO_MIP_DLSTRICT=0"))
    res = json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
    old = r["result"]
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": r["problem"], "solver": "ours", "threads": r["threads"], "seed": r["seed"], "tl": r["tl"], "result": res,
                            "wall": round(time.time() - t0, 1), "shard": "retrace", "env": "ENOMOTO_MIP_DLSTRICT=0", "orig_shard": r["shard"], "nproc": os.cpu_count(),
                            "old": {k: old.get(k) for k in ("status", "objective", "nodes", "first_solution_time")}, "at": time.strftime("%H:%M:%S")}) + "\n")
    print(r["problem"], r["threads"], res.get("status"), res.get("objective"), "old", old.get("status"), old.get("objective"), "trace_ok", trace_ok(res), flush=True)
