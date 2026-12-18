import json, glob, math, sys
from collections import defaultdict
D = sys.argv[1]
R = {}
for f in sorted(glob.glob(D + "/res_*.jsonl")):
    for l in open(f):
        if not l.strip(): continue
        r = json.loads(l); R[(r["problem"], r["cfg"])] = r  # 後の行 (取り直し) で上書き
P = sorted({p for p, _ in R})
def obj(p, c):
    r = R.get((p, c)); 
    if not r: return None, None
    x = r["result"]; o = x.get("objective")
    o = o if isinstance(o, (int, float)) and math.isfinite(o) else None
    return x.get("status"), o
def sense(p):
    for (q, c), r in R.items():
        if q != p: continue
        b, o = r["result"].get("bound"), r["result"].get("objective")
        if isinstance(b, (int, float)) and isinstance(o, (int, float)) and math.isfinite(b) and math.isfinite(o) and abs(b - o) > 1e-6 * max(1, abs(o)):
            return 1 if b < o else -1
    return 1
out = {"nosol": {}, "gaplose": {}}
for th in ("t1", "t4"):
    others = [c for c in ("scip", "highs", "v021", "nolcg") if (th == "t4" and c != "scip") or th == "t1"]
    nos, lose = [], []
    for p in P:
        st, o = obj(p, "def_" + th)
        if st is None or st == "infeasible": continue
        oth = {c: obj(p, f"{c}_{th}") for c in others}
        if o is None:
            who = [c for c, (s, v) in oth.items() if v is not None]
            nos.append((p, st, who))
            continue
        sg = sense(p)
        best = [v for s, v in oth.values() if v is not None]
        if best:
            b = min(best) if sg > 0 else max(best)
            g = (o - b) * sg / max(abs(o), abs(b), 1e-9)
            if g > 1e-6:
                lose.append((p, st, round(g, 4), [c for c, (s, v) in oth.items() if v is not None and (v - o) * sg < -1e-9 * max(1, abs(o))]))
    out["nosol"][th] = nos; out["gaplose"][th] = sorted(lose, key=lambda x: -x[2])
    print(f"== {th}: 解なし {len(nos)} (うち他が解を出した {sum(1 for x in nos if x[2])})")
    for x in nos: print("  ", x)
    print(f"== {th}: 主ギャップで負け {len(lose)}")
    for x in out["gaplose"][th][:40]: print("  ", x)
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False, indent=0)
