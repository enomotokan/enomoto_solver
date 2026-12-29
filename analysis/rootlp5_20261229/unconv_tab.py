"""unconv.jsonl の表: python3 unconv_tab.py"""
import json,re
from pathlib import Path
R=[json.loads(l) for l in open(Path(__file__).resolve().parent/"unconv.jsonl")]
D={(r["p"],r["suf"]):r for r in R}; P=[]; [P.append(r["p"]) for r in R if r["p"] not in P]
def f(r):
    s="\n".join(r["L"]); m=re.findall(r"CROSSOVER ipm status=(\w+) iters=(\d+)(.*)",s); e=m[-1] if m else ("-","0",""); t=re.findall(r"([\d.]+) CROSSOVER ipm status=\w+ iters=\d+ rel_res=\(.*\) t=",s)
    return e[0],int(e[1]),("retrying" in s),("keeping" in s),float(t[-1]) if t else None,r["t"],(r["res"] or "-").replace("RESULT ","")
print("| 問題 | 内点法の終わり b → u | 反復 | 内点法の秒 | 全体の秒 | 結果 b / u | 移った |\n|---|---|---|---|---|---|---|")
for p in P:
    if (p,"b") in D and (p,"u") in D:
        b,u=f(D[p,"b"]),f(D[p,"u"]); print(f"| {p} | {b[0]} → {u[0]} | {b[1]} → {u[1]} | {b[4]} → {u[4]} | {b[5]} → {u[5]} | {b[6][:32]} / {u[6][:32]} | {'はい'+('(元の点に戻す)' if u[3] else '') if u[2] else ''} |")
