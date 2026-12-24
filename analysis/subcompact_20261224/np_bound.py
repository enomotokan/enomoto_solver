"""木の中で縮める案の上限を外側の木の実測で絞る: python3 np_bound.py P58の結果.jsonl P58のログ NODEPROFの結果.jsonl NODEPROFのログ
外側の木の時間からサブ MIP (m_heur) を引いた分 W が、全部 (c = 1) または割合 c だけ列に比例するとする。固定の割合 g は暫定解の行から
(a) 最後の値が木の始めから効く、(b) その時点の値が次の暫定解まで効く (時間の階段)、の 2 通り。W を測っていない問題は W = 秒 (甘い側)。"""
import gzip, json, math, re, sys
f, L, f2, L2 = sys.argv[1:5]
rd = lambda f: {r["problem"]: r for r in map(json.loads, open(f)) if r["seed"] == 1 and r["threads"] == 1 and r["tag"].replace("sc_", "") == "off"}
A, B = rd(f), rd(f2); R = []
def log(L, r): return gzip.open(f"{L}/{r['tag']}_{r['problem']}_s1_t1.log.gz", "rt", errors="replace")
for p, r in A.items():
    q = B.get(p, r); t = q["result"].get("time") or q["wall"]; t = min(t, 300); h = None; a = []; sh = 1.0; d = {}
    for l in log(L2 if p in B else L, q):
        if re.search(r"SHRINK root LP end", l): a = []
        elif m := re.search(r"global fixed integers (\d+) of (\d+) \(newly", l): h = int(m[1]) / max(1, int(m[2]))
        elif (m := re.search(r"new incumbent \S+ at node (\d+) \(([\d.]+)s\)", l)) and h is not None: a.append((int(m[1]), float(m[2]), h)); h = None
        elif m := re.match(r"NODEPROF time (\S+)\s+([\d.]+) ms", l): d[m[1]] = d.get(m[1], 0) + float(m[2]) / 1e3
    a = [x for x in a if x[0] > 0] or a
    if q["result"].get("nodes", 0) < 50: a = []
    W = sum(d.values()) - d.get("m_heur", 0) if d else t
    ga = a[-1][2] if a else 0.0
    T0 = t - (sum(d.values()) if d else t)  # 木の始めの時刻
    gb = 0.0
    for i, x in enumerate(a): gb += x[2] * max(0, (a[i + 1][1] if i + 1 < len(a) else t) - max(x[1], T0))
    gb = min(gb / max(t - T0, 1e-9), ga)
    R.append((p, t, W, d.get("m_heur", 0) if d else None, ga, gb, p in B))
print("| 問題 | 秒 | 外側の木 (サブ MIP 抜き) の割合 | 固定 最後 | 固定 時間の平均 | 比の上限 (最後・c=1) |\n|---|---|---|---|---|---|")
for p, t, W, h, ga, gb, m in sorted(R, key=lambda x: -x[4] * x[2] / (x[1] + 10)):
    if m: print(f"| {p} | {t:.1f} | {W / t:.2f} | {ga:.2f} | {gb:.2f} | {(t - W * ga + 10) / (t + 10):.3f} |")
print(f"\n全 {len(R)} 問、測っていない問題のうち固定のあるもの: " + "、".join(f"{x[0]} {x[4]:.2f}" for x in sorted(R, key=lambda x: -x[4]) if not x[6] and x[4] > 0))
G = lambda c, i: math.exp(sum(math.log((x[1] - c * x[2] * x[i] + 10) / (x[1] + 10)) for x in R) / len(R))
print("\n| W のうち列に比例する割合 c | 固定 最後 | 固定 時間の平均 |\n|---|---|---|")
for c in (1, .7, .5, .3, .2): print(f"| {c:.0%} | {G(c, 4):.4f} | {G(c, 5):.4f} |")
