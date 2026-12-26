"""6b61b5443e (通算の予算 c 入り、作業木 es_sub) で、既定 (g)・通算なし (gf: 1T は 1f、4T は 1b)・通算あり (gc: 1T は 1fc、4T は 1bc)・f も b もない通算 1c (gn)・FVQq の後の文字 m・n・t・g 入り (gh: 1cmtg、gi: 1fcnmtg、gj: 1fcmtg。版 f17af8b614)・SUBDUP=abc (gd) を直列・交互に回す:
python3 drive3.py <区切りの分> <種> <問題:スレッド:腕+腕,...>。例 k1mushroom:1:g+gc。続きから回る。区切りを過ぎたら次の組を始めない"""
import json, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = "/home/user/es_sub"; end = time.time() + 60 * float(sys.argv[1]); s = int(sys.argv[2]); OUT = D / "res.jsonl"
def env(a, t): return {"g": {}, "gf": {"ENOMOTO_MIP_SUBSTOP": "1f" if t == 1 else "1b"}, "gc": {"ENOMOTO_MIP_SUBSTOP": "1fc" if t == 1 else "1bc"}, "gn": {"ENOMOTO_MIP_SUBSTOP": "1c"}, "gh": {"ENOMOTO_MIP_SUBSTOP": "1cmtg"}, "gi": {"ENOMOTO_MIP_SUBSTOP": "1fcnmtg"}, "gj": {"ENOMOTO_MIP_SUBSTOP": "1fcmtg"}, "gd": {"ENOMOTO_MIP_SUBDUP": "abc"}}[a]
for i, q in enumerate(sys.argv[3].split(",")):
    p, t, A = q.split(":"); t = int(t); A = A.split("+"); r = (i + s) % len(A); A = A[r:] + A[:r]
    d = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(OUT))}
    J = [[p, "ours", s, 300, f"{a}{t}", {**env(a, t), "THREADS": t}] for a in A if (p, s, f"{a}{t}") not in d]
    if not J: continue
    if time.time() > end: print("区切り", q); sys.exit(0)
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(J, f); f.flush(); subprocess.run([sys.executable, str(D / "run_ab.py"), f.name, str(OUT), W], check=True)
print("全部終わり")
