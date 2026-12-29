"""DWBOUND の番があったログで、列生成が終わった/進んだ時点の自分の下界・打ち切り値・最終の目的値を比べ、解待ちになっている問題を数える"""
import glob, gzip, re, os
from collections import defaultdict
os.chdir(os.path.dirname(os.path.abspath(__file__)) + "/.."); G = defaultdict(list)
F = [f for d in "dwchk_20261228 dwleak_20261228 dwsroot_20261228 slowsolved_20261229 badinc_20261228 rootsubmip_20261227 diveint_20261226 regscan_20261227 highsonly6_20261228 carrycount_20261229 losers3_20261228 noinc5_20261227 errens_20261226".split() for f in glob.glob(f"{d}/**/*.log.gz", recursive=True) if "highs_h" not in f]
nb = 0
for f in F:
    T = []; blk = None; tot = None
    try:
        for l in gzip.open(f, "rt", errors="replace"):
            if l.startswith("MIP: DWBOUND start:") and "no blocks" not in l: blk = l[20:80]
            elif l.startswith("MIP: DWBOUND turn"):
                m = re.search(r"own (\S+), limit (\S+), zero (\w+).*columns (\d+).*?\(([\d.]+)s\)\s*$", l)
                if m and m[3] == "false": T.append((float(m[1]), float(m[2]), int(m[4]), float(m[5]), "finished" in l))
            elif l.startswith("MIP: new incumbent"):
                last = l.split(); z = float(last[3]); zt = float(re.search(r"\(([\d.]+)s\)", l)[1])
                if T is not None: tot = (z, zt)
            elif l.startswith("MIP: solve returned"): end = l.split("returned ")[1].split(" (")[0]
    except Exception: continue
    if blk: nb += 1
    if T and tot:
        b = max(t[0] for t in T); t1 = next(t for t in T if t[0] == b); g = 1e-3 * max(1, abs(tot[0]))
        n = os.path.basename(f)[:-7]; G["着いた・解待ち" if b >= tot[0] - g and tot[1] > t1[3] + 1 else "着いた・解あり" if b >= tot[0] - g else "着かない"].append((n, b, tot, t1, end if 'end' in dir() else ""))
print("ログ", len(F), "ブロックあり", nb)
for k, v in G.items():
    print(k, len(v))
    if k == "着いた・解待ち":
        print("  本ごとの待ち (下界が着いた秒 → 最後の解の秒):", ", ".join(f"{x[0].split('neos-')[-1][:16]} {x[3][3]}→{x[2][1]}" for x in v))
    else: print("  ", sorted({re.sub(r'^(def|x1|new|scope0|B|p58def)_|_?(1T|4T|t1|t4|s\d|q\d|ours|4T60)(?=_|$)', '', x[0]) for x in v})[:60])
