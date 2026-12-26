"""SUBSTOP の既定 (bdef) と v3 に成分の直し (3a1be7f2e2) を足した版の入 (bfx) を直列・交互に回す: python3 drive.py <区切りの分> <種> [問題,...]。300 秒、1T と 4T。続きから回る。
区切りの時刻を過ぎたら次の (問題, スレッド数) の組を始めない (組の途中では切らない)。supportcase7 の 4T は別のセッションが測るので 1T だけ"""
import json, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = "/home/user/es_sub"; end = time.time() + 60 * float(sys.argv[1]); s = int(sys.argv[2])
P = "supportcase7 unitcal_7 roi5alpha10n8 uccase12 sing326 highschool1-aigio seymour1 cmflsp50-24-8-8 net12 netdiversion k1mushroom neos-848589".split()
PR = sys.argv[3].split(",") if len(sys.argv) > 3 else P; OUT = D / "res.jsonl"; ENV = {"bdef": {}, "bfx": {"ENOMOTO_MIP_SUBSTOP": "1"}}
for p in PR:
    for t in (1, 4):
        if p == "supportcase7" and t == 4: continue
        A = ["bdef", "bfx"]; A = A[::-1] if (P.index(p) + t // 4 + s) % 2 else A
        d = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
        J = [[p, "ours", s, 300, f"{a}{t}", {**ENV[a], "THREADS": t}] for a in A if (p, s, f"{a}{t}") not in d]
        if not J: continue
        if time.time() > end: print("区切り", p, t); sys.exit(0)
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(J, f); f.flush(); subprocess.run([sys.executable, str(D / "run_ab.py"), f.name, str(OUT), W], check=True)
print("全部終わり")
