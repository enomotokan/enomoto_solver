"""3529757248 (成分の直し 6915a265a3 入り) + 試作 SUBDUP の版で、既定 (e)・SUBSTOP の後継 (1T は 1f = ef、4T は 1b = eb)・SUBDUP=abc (ed) を直列・交互に回す:
python3 drive2.py <区切りの分> <種> [問題,...]。300 秒。続きから回る。区切りの時刻を過ぎたら次の (問題, スレッド数) の組を始めない (組の途中では切らない)。
SUBDUP は k1mushroom・supportcase7・uccase12・snp-02-004-104 だけ (snp は SUBSTOP を測らない)。札は 腕 + スレッド数。環境変数 ARMS (例 e,ed) で腕を絞る"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = "/home/user/es_dup"; end = time.time() + 60 * float(sys.argv[1]); s = int(sys.argv[2])
P = "seymour1 roi5alpha10n8 supportcase7 k1mushroom uccase12 net12 cmflsp50-24-8-8 sing326 unitcal_7 netdiversion highschool1-aigio neos-848589 snp-02-004-104".split()
DUP = {"k1mushroom", "supportcase7", "uccase12", "snp-02-004-104"}
ENV = {"e": {}, "ef": {"ENOMOTO_MIP_SUBSTOP": "1f"}, "eb": {"ENOMOTO_MIP_SUBSTOP": "1b"}, "ed": {"ENOMOTO_MIP_SUBDUP": "abc"}}
PR = sys.argv[3].split(",") if len(sys.argv) > 3 else P; OUT = D / "res.jsonl"; ARMS = os.environ.get("ARMS", "e,ef,eb,ed").split(",")
for p in PR:
    for t in (1, 4):
        A = ["e"] + (["ef" if t == 1 else "eb"] if p != "snp-02-004-104" else []) + (["ed"] if p in DUP else [])
        A = [a for a in A if a in ARMS]; r = (P.index(p) + t // 4 + s) % len(A); A = A[r:] + A[:r]
        d = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
        J = [[p, "ours", s, 300, f"{a}{t}", {**ENV[a], "THREADS": t}] for a in A if (p, s, f"{a}{t}") not in d]
        if not J: continue
        if time.time() > end: print("区切り", p, t); sys.exit(0)
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(J, f); f.flush(); subprocess.run([sys.executable, str(D / "run_ab.py"), f.name, str(OUT), W], check=True)
print("全部終わり")
