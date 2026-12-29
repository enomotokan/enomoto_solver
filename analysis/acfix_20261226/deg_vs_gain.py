"""根の LP の頂点の双対で被約費用が 0 でない非基底列の割合 (1 - d、d は LCGGAP の双対退化の度合い) と、
df の固定の本数・比 (秒+10、acd ÷ 既定) を問題ごとに並べる (HEAD5 の依頼 2026-12-29、CENTRALLS の highsonly6 6 節の見立て)。
python3 deg_vs_gain.py  (logs_ab の既定の腕のログから d・zrc、acd の腕のログから固定の本数を読む)"""
import json, gzip, re, math, os
H = os.path.dirname(os.path.abspath(__file__)); L = os.path.join(H, "logs_ab")
def grab(fn):
    if not os.path.exists(fn): return None
    t = gzip.open(fn, "rt", errors="replace").read()
    m = re.search(r"LCGGAP: root LP dual degeneracy d ([0-9.]+) \(basic \+ zero reduced cost / rows ([0-9.]+)\)", t)
    fx = re.search(r"ACFIX=d: .*newly fixed (\d+)", t); fl = "failed" if "zero-cost IPM failed" in t else None
    return (float(m.group(1)), float(m.group(2))) if m else None, int(fx.group(1)) if fx else fl
rows = []
for res, tl, pat in (("res_tip_oos.jsonl", 600, "{a}_t4_{p}_s{s}_t4_ours.log.gz"), ("res_w240_good.jsonl", 600, "{a}_t4_{p}_s{s}_t4_ours.log.gz"),
                     ("res_p58acd.jsonl", 300, "{a}_t4_{p}_s{s}_t4_ours.log.gz")):
    R = {}
    for l in open(os.path.join(H, res)):
        d = json.loads(l)
        if d["threads"] != 4 or "/" in d["problem"]: continue
        r = d["result"]; R.setdefault((d["problem"], d["seed"]), {})[d["tag"][:3]] = r["time"] if r["status"] == "optimal" else tl
    for (p, s), v in R.items():
        if len(v) < 2: continue
        g0 = grab(os.path.join(L, pat.format(a="def", p=p, s=s))); g1 = grab(os.path.join(L, pat.format(a="acd", p=p, s=s)))
        if not g0 or not g0[0] or not g1: continue
        rows.append((res.split("_")[1], p, s, 1 - g0[0][0], g0[0][1], g1[1], (v["acd"] + 10) / (v["def"] + 10)))
rows.sort(key=lambda x: x[3])
print("組 問題 種 | 1-d (被約費用が残る非基底の割合) | zrc | 固定 | 比")
for r in rows: print(f"{r[0]:5s} {r[1]:28s} {r[2]} | {r[3]:.4f} | {r[4]:.3f} | {r[5]} | {r[6]:.3f}")
# 固定の出た問題 (本数 > 0) と出ない問題で 1-d を比べ、1-d の小さい順の半分ずつで比の幾何平均を比べる
fx = [r for r in rows if isinstance(r[5], int) and r[5] > 0]; nf = [r for r in rows if not (isinstance(r[5], int) and r[5] > 0)]
med = lambda a: sorted(a)[len(a) // 2] if a else float("nan")
print(f"固定あり {len(fx)} 件: 1-d の中央値 {med([r[3] for r in fx]):.4f} / 固定なし {len(nf)} 件: {med([r[3] for r in nf]):.4f}")
h = len(rows) // 2; gm = lambda a: math.exp(sum(math.log(r[6]) for r in a) / len(a))
print(f"1-d の小さい半分 {h} 件の比 {gm(rows[:h]):.3f} / 大きい半分 {len(rows) - h} 件 {gm(rows[h:]):.3f}")
