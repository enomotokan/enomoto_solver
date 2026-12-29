"""根のラウンドごとの LCG: 実時間 (ROOTLCG の行の in this call) ÷ 数えた秒 (直前の LCGBANK の LCG for) を、手元の 1 スレッドのログから問題ごとに出す。python scan.py [分担 i n]"""
import glob, gzip, json, os, re, sys
from collections import defaultdict
os.chdir(os.path.dirname(os.path.abspath(__file__)) + "/.."); i, n = map(int, sys.argv[1:3])
names = {l.split("/")[-1][:-4] for l in glob.glob("../.miplib_cache/*.mps")} | set(re.findall(r"[\w.-]+", open("rel240g_20261228/problems.json").read())) | {os.path.basename(f)[:-7] for f in glob.glob("symrst_20261226/logs_scan/*.log.gz")}
F = sorted(f for f in glob.glob("*_2026122[6-9]/**/*.log.gz", recursive=True) if "highs" not in os.path.basename(f)); G = defaultdict(list)
for f in F:
    b = "_" + os.path.basename(f)[:-7] + "_"
    if re.search(r"_(t4|4T|4t)", b): continue
    t = b.strip("_").split("_"); c = ["_".join(t[a:e]) for a in range(len(t)) for e in range(a + 1, len(t) + 1)]; c = [x for x in c if x in names and len(x) > 2]
    if c: G[max(c, key=len)].append(f)
for p in sorted(G)[i::n]:
    v = G[p]; v = v[:: max(1, len(v) // 5)][:5]
    for f in v:
        W = C = 0.0; k = 0; acc = 0.0; mx = 0.0; X = {}
        try:
            for l in gzip.open(f, "rt", errors="replace"):
                if l.startswith("MIP: LCGBANK: q") and (m := re.search(r"LCG for ([\d.]+)s", l)): acc += float(m[1])
                elif l.startswith("MIP: ROOTLCG: ") and (m := re.match(r"MIP: ROOTLCG: (.*): closed \w+ \(([\d.]+)s in this call", l)):
                    w = float(m[2])
                    if "in the root LP" not in m[1] and acc > 0.02: W += w; C += acc; k += 1
                    acc = 0.0
                elif l.startswith("MIP: ROOTLCG l"): acc = 0.0
                elif l.startswith("TRSTAT: tree start"): break
        except Exception: continue
        if k: print(json.dumps(dict(p=p, f=f, n=k, wall=round(W, 2), cnt=round(C, 2))), flush=True)
