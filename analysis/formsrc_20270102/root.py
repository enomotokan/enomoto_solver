"""根の LP の前後だけを見る: python3 root.py <MPS の置き場> <秒> <並列> <文字> 問題 ... → root.jsonl。秒は目安 (並列)"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; M, TL, J, V = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=os.environ.get("PYTHONPATH", str(W / "python")), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_FORMUP=V)
def f(p):
    try: q = subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", f"{M}/{p}.mps.gz", TL, "1", "1e-4"], env=base, capture_output=True, text=True, errors="replace", timeout=float(TL) * 2 + 60).stderr
    except subprocess.TimeoutExpired as e: q = (e.stderr or b"").decode(errors="replace")
    r = dict(p=p, v=V, log=[l for l in q.splitlines() if "FORMUP" in l][:4]); open(D / "root.jsonl", "a").write(json.dumps(r, ensure_ascii=False) + "\n"); return r
with ThreadPoolExecutor(J) as E:
    for r in E.map(f, sys.argv[5:]): print(r["p"], *[re.sub(r"^MIP: ", "", l) for l in r["log"] if "FORMUP" in l] or ["-"], sep="\n   ", flush=True)
