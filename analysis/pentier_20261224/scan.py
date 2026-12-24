# benchmark-v2 のまだ見ていない問題の費用の比 A・B → scan240.jsonl (解かない)。段が 2 つ以上でない問題の mps は消す (自分が落としたものだけ)
import sys,json
from pathlib import Path
S=Path(__file__).resolve().parent; R=Path("/home/user/enomoto_solver/analysis"); sys.argv[1:]=["x"]; sys.path.insert(0,str(S)); import gap2
seen={json.loads(l)["problem"] for f in("res_cmp.jsonl","res_p58scan.jsonl","res_p58.jsonl") for l in open(R/"pentier_20261224"/f)}
O=S/"scan240.jsonl"; done={json.loads(l)["problem"] for l in open(O)} if O.exists() else set()
for p in (R/"coll2017_20261219/raw/benchmark-v2.test").read_text().split():
    p=p.replace(".mps.gz","").replace(".mps","")
    if p in seen or p in done: continue
    was=(gap2.V.DL/f"{p}.mps.gz").exists()
    try: r=gap2.get(p); d=dict(problem=p,ncol=int(r[0]),tiers=int(r[1]),A=float(r[2]),B=float(r[3]),cB=float(r[4]))
    except Exception as e: d=dict(problem=p,err=repr(e)[:200])
    with open(O,"a") as f: f.write(json.dumps(d)+"\n")
    g=gap2.V.DL/f"{p}.mps.gz"
    if not was and g.exists() and d.get("A",1)<=1: g.unlink()
