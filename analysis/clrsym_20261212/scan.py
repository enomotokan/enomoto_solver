"""CLRSYM の検出がどの問題で働くかを見る (1T、上限 1 秒、ログの CLRSYM の行だけ取る)。
python analysis/clrsym_20261212/scan.py → analysis/clrsym_20261212/scan.jsonl (途中から続けられる)"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
OUT = D / "scan.jsonl"
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
probs = sorted(p.stem for p in (WT / ".miplib_cache").glob("*.mps"))
for p in probs:
    if p in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_CLRSYM": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_THREADS": "1"})
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "1", "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=300)
        err = r.stderr
    except subprocess.TimeoutExpired as e:
        err = (e.stderr or b"").decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
    line = next((l for l in err.splitlines() if "CLRSYM" in l), None)
    m = re.search(r"CLRSYM: (\d+) classes on (\d+) partition rows \((\d+) outside columns\), clique (\d+) rows, fixed (\d+)", line or "")
    rec = {"problem": p, "line": line, "found": bool(m)}
    if m: rec.update(dict(zip(["s", "prows", "outside", "clique", "fixed"], map(int, m.groups()))))
    with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
    if m: print(json.dumps(rec), flush=True)
print("SCAN_DONE", flush=True)
