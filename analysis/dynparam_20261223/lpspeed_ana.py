"""候補 U の比べの集計 (H7if): python3 lpspeed_ana.py [種 ...]。res_lpspeed_*.jsonl と logs/lpspeed_<腕>_<問題>_s<種>_ours.log.gz から、
腕ごとに 秒・ノード・LU の手間 (主の TICKS の lu) ÷ 双対単体法の反復 (RANGECHK の行) = 1 反復あたりの LU の手間・1 反復あたりの秒 (ノードの LP の秒 ÷ 反復、node diag)・
polish の回数 ÷ 反復・数値で捨てた証明の数を並べ、(秒+10) の相乗平均の比 (腕/def) と、ノード数が def と同じ組の比を出す。"""
import gzip, glob, json, math, re, sys
SEEDS = [int(s) for s in sys.argv[1:]] or [1, 2, 3]
ARMS = ["half", "def", "dbl", "dyn"]
R = {}
for f in glob.glob("res_lpspeed_*.jsonl"):
    if "_dc_" in f: continue
    for l in open(f):
        r = json.loads(l)
        if r["seed"] in SEEDS: R.setdefault((r["problem"], r["seed"]), {})[r["tag"].split("_")[1]] = r
RT = re.compile(r"^MIP: TICKS cpu [\d.]+ total \d+ .* lpit (\d+) lu (\d+)", re.M)
RD = re.compile(r"RANGECHK: dual simplex iterations (\d+) \(polish calls (\d+)")
RN = re.compile(r"node diag: nodes \d+ node LPs (\d+) mean rows [\d.]+ iters (\d+) \([\d.]+/LP\) LP secs ([\d.]+)")
RU = re.compile(r"rejected as numerically unreliable (\d+)")
def logv(p, s, a):
    try: t = gzip.open(f"logs/lpspeed_{a}_{p}_s{s}_ours.log.gz", "rt", errors="replace").read()
    except OSError: return {}
    d = {}
    m = RT.findall(t); d["lu"] = int(m[-1][1]) if m else None
    m = RD.findall(t)
    if m: d["dit"], d["pol"] = int(m[-1][0]), int(m[-1][1])
    m = RN.findall(t)
    if m: d["nlp"], d["nit"], d["nsec"] = int(m[-1][0]), int(m[-1][1]), float(m[-1][2])
    m = RU.findall(t); d["unrel"] = int(m[-1]) if m else None
    return d
T = lambda r: r["result"]["time"] if r["result"]["status"] in ("optimal", "infeasible") else r["tl"]
print("| 問題 | 種 | 腕 | 秒 | ノード | LU 手間/反復 | μs/反復 (ノードの LP) | polish/千反復 | 数値で捨てた |")
print("|---|---|---|---|---|---|---|---|---|")
ratio = {a: [] for a in ARMS}; same = {a: [] for a in ARMS}
for (p, s), v in sorted(R.items()):
    if not all(a in v for a in ARMS): continue
    for a in ARMS:
        r = v[a]; d = logv(p, s, a)
        lpi = f"{d['lu']/d['dit']:.0f}" if d.get("lu") and d.get("dit") else "-"
        us = f"{d['nsec']/d['nit']*1e6:.1f}" if d.get("nit") else "-"
        pol = f"{d['pol']/d['dit']*1e3:.1f}" if d.get("dit") else "-"
        print(f"| {p} | {s} | {a} | {T(r):.1f} | {r['result'].get('nodes')} | {lpi} | {us} | {pol} | {d.get('unrel')} |")
        lr = math.log((T(r) + 10) / (T(v['def']) + 10)); ratio[a].append(lr)
        same[a].append(0.0 if r["result"].get("nodes") == v["def"]["result"].get("nodes") else lr)
for a in ARMS:
    if a == "def" or not ratio[a]: continue
    n = len(ratio[a]); m = sum(ratio[a]) / n; m2 = sum(same[a]) / n
    print(f"{a}/def: {math.exp(m):.3f} (組 {n})、ノード数が同じ組を 1 とみた比 {math.exp(m2):.3f} (同じ組 {sum(1 for x in same[a] if x == 0.0)})")
