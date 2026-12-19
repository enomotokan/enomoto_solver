"""crash と記録された CP-SAT の回 (worker.py が解なしの下界 NA を JSON にできなかった回) を、直した worker.py で取り直す。
python refix.py → res_fix.jsonl (summ.py は res_s*.jsonl の後に読み、同じ組を置き換える)。この回はどれも 1〜7 秒で終わっていた。"""
import glob, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
OUT = D / "res_fix.jsonl"
done = set()
if OUT.exists():
    done = {(r["problem"], r["threads"]) for r in map(json.loads, OUT.read_text().splitlines())}
todo = []
for g in sorted(glob.glob(str(D / "res_s*.jsonl"))):
    for l in open(g, encoding="utf-8"):
        r = json.loads(l)
        if r["solver"] == "cpsat" and r["result"].get("status") == "crash" and (r["problem"], r["threads"]) not in done:
            todo.append(r)
for r in todo:
    mps = WT / ".miplib_cache" / f"{r['problem']}.mps"
    t0 = time.time()
    p = subprocess.run([sys.executable, str(D / "worker.py"), "cpsat", str(mps), str(r["tl"]), str(r["threads"]), str(r["seed"])], cwd=WT,
                       capture_output=True, text=True)
    res = json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": r["problem"], "solver": "cpsat", "threads": r["threads"], "seed": r["seed"], "tl": r["tl"], "result": res,
                            "wall": round(time.time() - t0, 1), "shard": "fix", "orig_shard": r["shard"], "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
    print(r["problem"], r["threads"], res.get("status"), res.get("objective"), flush=True)
