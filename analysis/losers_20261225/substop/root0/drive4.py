"""文字 p 入りの版 (作業木 es_sub を作り直したもの) で、既定 (k)・1bp (kp)・1byp (ky)・1b (kb)・1bpq (kq) を直列・交互に回す:
python3 drive4.py <区切りの分> <種> <問題:スレッド:腕+腕,...>。続きから回る。DIVEINT は既定になる予定 (bb90e4ee5e) なので全部の腕で 1 にする。区切りを過ぎたら次の組を始めない"""
import json, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = "/home/user/es_sub"; end = time.time() + 60 * float(sys.argv[1]); s = int(sys.argv[2]); OUT = D / "res.jsonl"
def env(a, t): return {"ENOMOTO_MIP_DIVEINT": "1"} if a == "k" else {"ENOMOTO_MIP_DIVEINT": "1", "ENOMOTO_MIP_SUBSTOP": {"kp": "1bp", "ky": "1byp", "kb": "1b", "kq": "1bpq"}[a]}
for i, q in enumerate(sys.argv[3].split(",")):
    p, t, A = q.split(":"); t = int(t); A = A.split("+"); r = (i + s) % len(A); A = A[r:] + A[:r]
    d = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(OUT))}
    J = [[p, "ours", s, 300, f"{a}{t}", {**env(a, t), "THREADS": t}] for a in A if (p, s, f"{a}{t}") not in d]
    if not J: continue
    if time.time() > end: print("区切り", q); sys.exit(0)
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(J, f); f.flush(); subprocess.run([sys.executable, str(D / "run_ab.py"), f.name, str(OUT), W], check=True)
print("全部終わり")
