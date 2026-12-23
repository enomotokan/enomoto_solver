"""lpstall coll (FMjE、NODECUTS の取り決め): pick.json の 30 問を 1T・種 1・300 秒で、先に入 (ENOMOTO_T_PRICE_DROP=1、札 on) を回し、
ログの PRICEDROP の行の D (印がなければ飛ばしていた行を残した延べ数) が 0 なら切 (札 off) を省いて「同じ」と数え、0 でなければ続けて切を回す。
作業木は /home/user/es_pd (f8a25a170)。python3 drive.py (続きから回る)"""
import gzip, json, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
P = [p for v in json.load(open(D / "pick.json")).values() for p in v]
WT = "/home/user/es_pd"
pat = re.compile(r"PRICEDROP: pivot check failures (\d+) \(polish (\d+)\), dual solves with a failure (\d+), small rho rows kept (\d+), row max checks (\d+)")
def run(p, tag, env):
    j = D / f"job_{tag}.json"
    j.write_text(json.dumps([[p, "ours", 1, 300, tag, env]]))
    subprocess.run([sys.executable, str(D / "run_pd.py"), str(j), str(D / "res_pd_FMjE.jsonl"), WT], check=False)
def kept(p):
    v = None
    for l in gzip.open(D / f"logs/on_{p}_s1_ours.log.gz", "rt", errors="replace"):
        m = pat.search(l)
        if m: v = int(m.group(4))
    return v
for p in P:
    run(p, "on", {"ENOMOTO_T_PRICE_DROP": "1"})
    k = kept(p)
    if k == 0:
        with open(D / "same.txt", "a") as f: f.write(f"{p} D=0\n")
    else:
        run(p, "off", {})
