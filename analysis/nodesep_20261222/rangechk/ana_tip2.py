"""nodesep 5.21: 先端の =1 (tip_r1) と =2 (tip_r2) の比べ。res_tip_*.jsonl と logs/ の RANGECHK の行から、
問題・種ごとの秒 (時間切れは上限)・ノード・目的値・反転の回数・見逃した量の最大の倍率を並べ、(秒 + 10) の相乗平均の比を出す。
python3 ana_tip.py [札の後ろ (既定 "" = 1T、"_t4" = 4T)]"""
import gzip, json, math, re, sys, glob
suf = sys.argv[1] if len(sys.argv) > 1 else ""
R = {}
for f in glob.glob("res_*.jsonl"):
    for l in open(f):
        r = json.loads(l)
        R[(r["tag"], r["problem"], r["seed"])] = r
pf = re.compile(r"polish calls with flips (\d+)")
pm = re.compile(r"RANGECHK missed: checks (\d+), with a missed gain > 0 (\d+), sum over TOL\*max\(1,\|obj\|\) > 1 (\d+), max ratio (\S+)")
def rc(tag, p, s):
    fl = mi = None
    try:
        for l in gzip.open(f"logs/{tag}_{p}_s{s}_ours.log.gz", "rt", errors="replace"):
            m = pf.search(l)
            if m: fl = int(m.group(1))
            m = pm.search(l)
            if m: mi = (int(m.group(3)), float(m.group(4)))
    except FileNotFoundError:
        pass
    return fl, mi
A, B = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("r1", "r2")
P0 = sys.argv[4] if len(sys.argv) > 4 else "tip"
pairs = [(f"{P0}_{A}" + suf, f"{P0}_{B}" + suf), (f"{P0}_fn_{A}" + suf, f"{P0}_fn_{B}" + suf)]
print("| 問題 | 腕 | 種 | =1 秒 | =2 秒 | =1 ノード | =2 ノード | =1 目的値 | =2 目的値 | 反転 =1/=2 | =2 の見逃し (>1 の回, 最大倍率) |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
lr = []
for a, b in pairs:
    for (t, p, s) in sorted(k for k in R if k[0] == a):
        if (b, p, s) not in R: continue
        x, y = R[(a, p, s)]["result"], R[(b, p, s)]["result"]
        ta = x.get("time", 300) if x.get("status") == "optimal" else R[(a, p, s)]["tl"]
        tb = y.get("time", 300) if y.get("status") == "optimal" else R[(b, p, s)]["tl"]
        fa, _ = rc(a, p, s); fb, mb = rc(b, p, s)
        lr.append(math.log((tb + 10) / (ta + 10)))
        print(f"| {p} | {'fn' if 'fn' in a else 'def'} | {s} | {ta:.1f} | {tb:.1f} | {x.get('nodes')} | {y.get('nodes')} | {x.get('objective')} | {y.get('objective')} | {fa}/{fb} | {mb} |")
if lr:
    print(f"\n{len(lr)} 組、(秒 + 10) の相乗平均の比 =2/=1 = {math.exp(sum(lr) / len(lr)):.3f}")
