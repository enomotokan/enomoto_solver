"""版 (作業木) または環境変数の違う腕を、種ごとに順を回して 1 本ずつ走らせる。
python3 run_rot.py 組.json res.jsonl
組.json = {"problem", "tl", "seeds", "arms": [[札, ソルバー, 作業木, {環境変数}], ...]}
途中の種の組は最後まで続けて走らせる。始めから 4000 秒を過ぎたら次の種には入らない (続きは同じ命令で)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
C = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]).resolve(); T0 = time.time(); A = C["arms"]
def done():
    return {(r["tag"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
for i, s in enumerate(C["seeds"]):
    left = [a for a in A[i % len(A):] + A[:i % len(A)] if (a[0], s) not in done()]
    if not left: continue
    if time.time() - T0 > 4000: print("続きあり: 種", s, flush=True); break
    for tag, solver, wt, env in left:
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump([[C["problem"], solver, s, C["tl"], tag, env]], f); f.flush()
            subprocess.run([sys.executable, str(D / "run_ab.py"), f.name, str(OUT), wt], check=True)
