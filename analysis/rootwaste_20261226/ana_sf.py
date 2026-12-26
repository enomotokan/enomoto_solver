"""SB_FRESH_LU の入と切の比べ: python3 ana_sf.py res_*.jsonl 札の頭 (p58・h10)
問題ごとに状態・ノード・目的値・秒と、入のログの使い回しの回数、強分枝の秒 (ログの最後の sb_secs) を並べ、解けた問題の一致を数える"""
import gzip, json, re, sys, math
from pathlib import Path
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R.setdefault(r["problem"], {})[r["tag"]] = r
pre = sys.argv[2]
def sbsecs(tag, p):
    f = Path("logs") / f"{tag}_{p}_s1_ours.log.gz"
    if not f.exists(): return None, None
    t = gzip.open(f, "rt").read()
    sb = re.findall(r"sb_secs ([0-9.]+)", t); fr = re.findall(r"SB_FRESH_LU \(this thread\): parent bases factored and kept (\d+), strong branching children started from the kept factorization (\d+)", t)
    return (float(sb[-1]) if sb else 0.0), (tuple(map(int, fr[-1])) if fr else None)
same = diff = 0; rows = []; lr = []
for p, a in sorted(R.items()):
    off, on = a.get(f"{pre}_sfoff"), a.get(f"{pre}_sfon")
    if not off or not on: continue
    xo, xn = off["result"], on["result"]
    so, _ = sbsecs(f"{pre}_sfoff", p); sn, fr = sbsecs(f"{pre}_sfon", p)
    solved = xo["status"] == "optimal" and xn["status"] == "optimal"
    eq = (xo["status"], xo["nodes"], xo["objective"]) == (xn["status"], xn["nodes"], xn["objective"])
    if solved: same += eq; diff += not eq
    if solved and eq: lr.append(math.log((xn["time"] + 10) / (xo["time"] + 10)))
    rows.append((p, xo["status"], xo["nodes"], xn["nodes"], round(xo["time"], 1), round(xn["time"], 1), so, sn, fr, eq))
for r in rows:
    if (r[8] and r[8][1] > 0) or not r[9]: print(*r)
print(f"両方解けた問題: 一致 {same}、違い {diff}。使い回しが 1 回以上の問題 {sum(1 for r in rows if r[8] and r[8][1] > 0)} / {len(rows)}。"
      f"両方解けて一致した問題の時間の比 (秒+10 の幾何平均) {math.exp(sum(lr)/max(len(lr),1)):.3f}")
