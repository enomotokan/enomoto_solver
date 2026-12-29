"""机上の当てはめ: 整数刻みの目的の根のカットのループを「直前の半分の時間の上がりの速さで、切り上げた下界が次の段へ進むまでの時間 > ここまでのループの時間」で止めたら、何秒省けて何を失うか。
python latstop.py → 問題ごとの表。入力は手元のログ (12-24 以降・当方・1 問 6 本まで)。最初の根のループだけを見る。時間は壁時計なので目安"""
import glob, gzip, json, math, os, re, sys
from collections import defaultdict
os.chdir(os.path.dirname(os.path.abspath(__file__)) + "/..")
names = {l.split("/")[-1][:-4] for l in glob.glob("../.miplib_cache/*.mps")} | set(re.findall(r"[\w.-]+", open("rel240g_20261228/problems.json").read())) | {os.path.basename(f)[:-7] for f in glob.glob("symrst_20261226/logs_scan/*.log.gz")}
names = {n for n in names if len(n) > 2}
F = []
for d in "tickscan_20261224 symrst_20261226 memtree_20261224 rootwaste_20261226 badinc_20261228 diveint_20261226 regscan_20261227 carrycount_20261229 rootsubmip_20261227 dwchk_20261228 noinc5_20261227 slowsolved_20261229 highsonly6_20261228 boundgap_20261224".split(): F += [f for f in glob.glob(f"{d}/**/*.log.gz", recursive=True) if "highs_h" not in f and "_highs" not in f]
G = defaultdict(list); pat = {}
for f in F:
    b = "_" + re.sub(r"\.log\.gz$", "", os.path.basename(f)) + "_"; c = [n for n in (m for k in range(1) for m in names) if f"_{n}_" in b]
    if c: G[max(c, key=len)].append(f)
def loop(f):
    lat = None; off = 0.0; R = []; lp = None
    for l in gzip.open(f, "rt", errors="replace"):
        if lat is None and l.startswith("MIP: OBJINT c: lattice Some(ObjLat"):
            m = re.search(r"s: ([-\d.e]+), base: ([-\d.e]+).*offset ([-\d.e]+)\)", l)
            if m: lat = (float(m[1]), float(m[2]) + float(m[3]))
        elif lp is None and (m := re.match(r"MIP: root LP ([-\d.e]+) \(\d+ iters, ([\d.]+)s\)", l)): lp = (float(m[2]), float(m[1]))
        elif lp and (m := re.match(r"MIP: cut round (\d+): \d+ cuts .*obj ([-\d.e]+) \(([\d.]+)s\)", l)): R.append((float(m[3]), float(m[2])))
        elif "cut loop done" in l or "TRSTAT: tree start" in l: break
    return lat, lp, R
def sim(lat, lp, R):
    s, b = lat; ce = lambda z: math.ceil((z - b) / s - 1e-6) * s + b; P = [lp] + R; t0 = lp[0]
    for i in range(3, len(P)):
        t, z = P[i]; T = t - t0; h = [p for p in P[:i] if p[0] <= t - T / 2]; r = (z - h[-1][1]) / max(t - h[-1][0], 1e-9)
        if T > 0 and ce(z) - z > 1e-6 * s and (r <= 1e-12 or (ce(z) - z) / r > T): return i, t, z, ce
    return None
if __name__ == "__main__":
    out = []; n = 0; nl = 0
    for p, fs in sorted(G.items()):
        fs.sort(); fs = fs[:: max(1, len(fs) // 6)][:6]
        for f in fs:
            try: lat, lp, R = loop(f)
            except Exception: continue
            if not lp or len(R) < 3: continue
            n += 1
            if not lat or lat[0] <= 0: continue
            nl += 1; r = sim(lat, lp, R)
            if r:
                i, t, z, ce = r; te, ze = R[-1]; out.append((p, len(R), i, te - t, te - lp[0], round((ce(ze) - ce(z)) / lat[0]), (ze - z) / max(ze - lp[1], 1e-9), f))
    print(f"問題 {len(G)}、ループのあるログ {n}、うち整数刻み {nl}、止めが働く {len(out)}")
    H = defaultdict(list); [H[o[0]].append(o) for o in out]
    print("| 問題 | 本 | ラウンド → 止め所 | 省く秒 (中央) | ループの秒 | 切り上げた下界で失う段 (最大) | 失う上がりの割合 (中央) |\n|---|---|---|---|---|---|---|")
    md = lambda v: sorted(v)[len(v) // 2]
    for p, v in sorted(H.items(), key=lambda t: -md([o[3] for o in t[1]])): print(f"| {p} | {len(v)} | {md([o[1] for o in v])} → {md([o[2] for o in v])} | {md([o[3] for o in v]):.1f} | {md([o[4] for o in v]):.1f} | {max(o[5] for o in v)} | {md([o[6] for o in v]):.2f} |")
