"""SUBSTOP v2 の広さ: 木の途中で止まる型の 10 問、1T (FMjE の分、HEAD5 の依頼)。python3 drive.py <区切りの分> <種> [問題,...]
既定 (def) と入 (ss = ENOMOTO_MIP_SUBSTOP=1) を同じ台で直列・交互に回す。300 秒、1T、OPENBLAS_NUM_THREADS=1。続きから回る。
版は作業木 /home/user/es_ss (f6832bbe4a、../root0 と同じ版)。4T は FVQq が持つ。区切りの時刻を過ぎたら次の問題を始めない (問題の 2 腕の途中では切らない)。
腕の順は問題の番と種で入れ替える。
環境変数 V=3 で v3 (作業木 /home/user/es_ss3、bce7c28a30) を回し、札を def1v3 / ss1v3、結果を res_v3.jsonl にする。
V=f で文字 f の版 (作業木 /home/user/es_ss4、d00c3530c5) を回し、ss の腕を ENOMOTO_MIP_SUBSTOP=1f にして、札を def1f / ss1f、結果を res_f.jsonl にする。
V=c で文字 c の版 (作業木 /home/user/es_1fc、4fb56a602b) を回し、ss の腕を ENOMOTO_MIP_SUBSTOP=1fc にして、札を def1fc / ss1fc、結果を res_fc.jsonl にする。
10teams・swath1・supportcase7 (問題の一覧の外、指定したときだけ。10teams・swath1 は P58 で 1f が大きく負けた問題) のうち supportcase7 は FVQq の回 (../res_f1.jsonl) に合わせて 600 秒。
V=g で作業木を環境変数 WT、札の後ろを SUF、腕を SS (例 "fcn,fcnt,fcmt": 腕 a の ENOMOTO_MIP_SUBSTOP は "1" + a) にして、def と SS の腕を回し、結果を res_<SUF>.jsonl にする。
腕の順は問題の番と種の分だけ回す。環境変数 ARMS (既定 "def,ss"。V=g では既定で全部) で回す腕を絞れる。1 走は run_ab.py (../root0/run_ab.py の写し) で、結果は res.jsonl、ログは logs/ (git には入れない)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; V = os.environ.get("V", "2"); G = V == "g"; W = os.environ["WT"] if G else {"2": "/home/user/es_ss", "3": "/home/user/es_ss3", "f": "/home/user/es_ss4", "c": "/home/user/es_1fc"}[V]; SUF = os.environ["SUF"] if G else {"2": "", "3": "v3", "f": "f", "c": "fc"}[V]; end = time.time() + 60 * float(sys.argv[1]); s = int(sys.argv[2])
P = "fast0507 mushroom-best cvs16r128-89 neos-4413714-turia nexp-150-20-8-5 uccase9 rail507 brazil3 satellites2-60-fs blp-ar98".split()
PR = sys.argv[3].split(",") if len(sys.argv) > 3 else P; OUT = D / (f"res_{SUF}.jsonl" if G else {"2": "res.jsonl", "3": "res_v3.jsonl", "f": "res_f.jsonl", "c": "res_fc.jsonl"}[V]); ENV = {"def": {}, "ss": {"ENOMOTO_MIP_SUBSTOP": {"f": "1f", "c": "1fc"}.get(V, "1")}}
SS = os.environ.get("SS", "").split(",") if G else ["ss"]
if G: ENV.update({a: {"ENOMOTO_MIP_SUBSTOP": "1" + a} for a in SS})
for p in PR:
    A = ["def"] + SS; k = ((P + ["supportcase7", "10teams", "swath1"]).index(p) + s) % len(A); A = A[k:] + A[:k]
    d = {(r["problem"], r["seed"], r["tag"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
    J = [[p, "ours", s, 600 if p == "supportcase7" else 300, f"{a}1{SUF}", {**ENV[a], "THREADS": 1}] for a in A if a in os.environ.get("ARMS", ",".join(["def"] + SS)).split(",") and (p, s, f"{a}1{SUF}") not in d]
    if not J: continue
    if time.time() > end: print("区切り", p); sys.exit(0)
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(J, f); f.flush(); subprocess.run([sys.executable, str(D / "run_ab.py"), f.name, str(OUT), W], check=True)
print("全部終わり")
