"""ROOTHEUR_ALLOC の止める規則を rh_t1.jsonl の上で机上に試す: python sim.py [種の数]
試作 (gapalloc.rs の RootHeurAlloc) と同じ規則: 腕は全ヒューリスティクスで 1 つの Beta(1+成果, 1+(回数−成果)) を共有し、
1 本あたりの手間 (秒の平均) で割った抽出が、木 (Beta(1,1) ÷ 根の LP の秒) の抽出に負けたら、残りを全部飛ばす。
回数 0 のときは止めない。成果は暫定解なし→ありで 1、改善は (z0−z1)/(z0−根の下界) を [0,1] に切ったもの。
手間は秒で数える (記録に 1 本目の前の手間の目盛がないため。試作は tick で数える)。"""
import json, math, random, re, sys
from pathlib import Path
D = Path(__file__).parent
NS = int(sys.argv[1]) if len(sys.argv) > 1 else 200

def zv(s):
    m = re.match(r"Some\((.+)\)", s)
    return float(m.group(1)) if m else None

def gain(h, rb):
    z0, z1 = zv(h["z0"]), zv(h["z1"])
    if z1 is None: return 0.0
    if z0 is None: return 1.0
    den = z0 - rb if rb is not None else 0.0
    if den <= 0: return 0.0
    return min(max((z0 - z1) / den, 0.0), 1.0)

def lnbeta(rng, a, b):
    x, y = rng.gammavariate(a, 1.0), rng.gammavariate(b, 1.0)
    return math.log(max(x, 1e-300)) - math.log(max(x + y, 1e-300))

rows = []
for l in open(D / "rh_t1.jsonl"):
    r = json.loads(l)
    log = (D / "logs" / "t1" / f"{r['problem']}.log").read_text(errors="replace")
    m = re.search(r"root LP work: [\d.]+ tick-s \(\d+ iters, ([\d.]+)s\)", log)
    lp = max(float(m.group(1)) if m else 0.0, 1e-3)
    hs = [h for h in r["heurs"] if "secs" in h]
    rb = r["root_bound"]
    seq = [(h["name"], max(h["secs"], 1e-3), gain(h, rb), zv(h["z1"]) is not None and zv(h["z0"]) is None) for h in hs]
    rows.append((r["problem"], lp, seq, sum(s for _, s, _, _ in seq)))

tot_all = sum(t for *_, t in rows)
first_all = sum(1 for _, _, seq, _ in rows if any(f for *_, f in seq))
saved = 0.0; lost_first = 0.0; lost_gain = 0.0; gain_all = sum(g for _, _, seq, _ in rows for _, _, g, _ in seq)
per = {}
for p, lp, seq, tot in rows:
    sv = lf = lg = 0.0
    for k in range(NS):
        rng = random.Random(hash((p, k)) & 0xffffffff)
        n = g = t = 0.0
        stop = None
        for i, (nm, s, gg, f) in enumerate(seq):
            if n > 0:
                lh = lnbeta(rng, 1 + g, 1 + (n - g)) - math.log(max(t / n, 1e-3))
                lt = lnbeta(rng, 1, 1) - math.log(lp)
                if lt > lh:
                    stop = i; break
            n += 1; g += gg; t += s
        if stop is not None:
            rest = seq[stop:]
            sv += sum(s for _, s, _, _ in rest)
            lf += any(f for *_, f in rest) and not any(f for *_, f in seq[:stop])
            lg += sum(gg for _, _, gg, _ in rest)
    per[p] = (sv / NS, lf / NS, lg / NS, tot, lp)
    saved += sv / NS; lost_first += lf / NS; lost_gain += lg / NS
print(f"問題 {len(rows)}・種 {NS}: 根のヒューリスティクス計 {tot_all:.1f} 秒のうち飛ばす期待 {saved:.1f} 秒 ({100*saved/tot_all:.0f}%)")
print(f"根で初めて解の出る問題 {first_all} のうち、それを失う期待 {lost_first:.2f} 問。成果の和 {gain_all:.2f} のうち失う期待 {lost_gain:.2f}")
print("問題\t計秒\t根LP秒\t飛ばす秒\t初解を失う率\t失う成果")
for p, (sv, lf, lg, tot, lp) in sorted(per.items(), key=lambda kv: -kv[1][3]):
    if tot > 1 or lf > 0:
        print(f"{p}\t{tot:.1f}\t{lp:.2f}\t{sv:.1f}\t{lf:.2f}\t{lg:.2f}")
