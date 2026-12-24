"""240 問で、カットの前の根の LP の値を当方と HiGHS で比べる。python3 survey.py 並べる本数
当方: es_g5b (da7734c38)、1T・種 1、上限 150 秒、根の LP の行が出たら止める。HiGHS: 前処理の後の LP を解く (前処理 + LP で 150 秒)。
結果は survey.jsonl (続きから回る)。MPS が 150 MB を超える問題は飛ばして記録する。"""
import json, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; C = D.parents[1] / ".miplib_cache"; O = D / "survey.jsonl"; L = threading.Lock()
done = {(r["problem"], r["who"]) for r in map(json.loads, open(O))} if O.exists() else set()
def put(r):
    with L, open(O, "a") as f: f.write(json.dumps(r) + "\n")
def go(p):
    if C.joinpath(p + ".mps").stat().st_size > 150e6: put({"problem": p, "who": "skip", "mb": round(C.joinpath(p + ".mps").stat().st_size / 1e6)}); return
    for who, cmd in (("ours", ["olp.py", p, "def", "150"]), ("highs", ["hlp.py", p, "none", "120"])):
        if (p, who) in done: continue
        try: q = subprocess.run([sys.executable, *cmd], capture_output=True, text=True, timeout=200, cwd=D); r = json.loads(q.stdout.strip().splitlines()[-1])
        except subprocess.TimeoutExpired: r = {"problem": p, "timeout": True}
        except Exception as e: r = {"problem": p, "error": repr(e)[:200]}
        put({**r, "who": who})
P = [p for p in json.load(open(D / "probs240.json")) if (p, "skip") not in done]
miss = [p for p in P if not C.joinpath(p + ".mps").exists()]
if miss: print("MPS がない", len(miss), miss[:5])
P = sorted((p for p in P if p not in miss), key=lambda p: C.joinpath(p + ".mps").stat().st_size)
with ThreadPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(go, P))
print("done")
