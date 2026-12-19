"""rootlpp の集計: python analysis/rootlpp_20261209/summ.py <res.jsonl> <腕A> <腕B> [上限秒]
時間に 10 秒を足した相乗平均の比 (ブートストラップ 90%)、解けた数、根の下界の上がり/下がり、ROOTLPP の固定と端数の列・秒の和"""
import json, math, random, re, sys
f, a, b = sys.argv[1], sys.argv[2], sys.argv[3]
TL = float(sys.argv[4]) if len(sys.argv) > 4 else 60
d = {}
for l in open(f):
    r = json.loads(l); res = r["result"]; st = res.get("status")
    t = min(res.get("time", TL), TL) if st in ("optimal", "infeasible") else TL
    d[(r["problem"], r["seed"], r["cfg"].split("_t")[0])] = (t, st in ("optimal", "infeasible"), res.get("root_bound"), res, r)
keys = sorted({(p, s) for p, s, c in d if (p, s, a) in d and (p, s, b) in d})
rs = [math.log((d[(p, s, b)][0] + 10) / (d[(p, s, a)][0] + 10)) for p, s in keys]
g = math.exp(sum(rs) / len(rs)); random.seed(0)
bs = sorted(math.exp(sum(random.choice(rs) for _ in rs) / len(rs)) for _ in range(2000))
sa = sum(d[(p, s, a)][1] for p, s in keys); sb = sum(d[(p, s, b)][1] for p, s in keys)
up = dn = 0
for p, s in keys:
    x, y = d[(p, s, a)][2], d[(p, s, b)][2]
    if x is None or y is None: continue
    tol = 1e-6 * max(1, abs(x))
    up += y > x + tol; dn += y < x - tol
print(f"{b}/{a}: {g:.3f} [{bs[100]:.3f}, {bs[1899]:.3f}] n={len(keys)}; 解けた {a} {sa} / {b} {sb}; 根の下界 上がった {up} 下がった {dn}")
# ROOTLPP の行の和
fix = frac = 0; secs = 0.0; nprob = 0; taken = 0; rows = 0
for p, s in keys:
    ext = d[(p, s, b)][3].get("ext") or []
    hit = False
    for l in ext:
        m = re.search(r"integer columns fixed (?:globally )?(\d+) \(fractional in the root LP (\d+)\)", l)
        if m and "ROOTLPP" in l:
            fix += int(m.group(1)); frac += int(m.group(2)); hit = hit or int(m.group(1)) > 0
        m = re.search(r"ROOTLPP: probed .*; ([\d.]+)s \(restarts", l)
        if m: secs += float(m.group(1))
        m = re.search(r"bounds taken (\d+)", l)
        if m: taken += int(m.group(1))
        m = re.search(r"rows to the LCG (\d+)", l)
        if m: rows += int(m.group(1))
    nprob += hit
print(f"  ROOTLPP ({b}): 固定した整数列 {fix} (根の LP で端数 {frac})、固定の出た組 {nprob}、一括の秒の和 {secs:.2f}、並べた形で取り込んだ境界 {taken}、LCG への行 {rows}")
big = sorted(((d[(p, s, b)][0] + 10) / (d[(p, s, a)][0] + 10), p, s, round(d[(p, s, a)][0], 1), round(d[(p, s, b)][0], 1)) for p, s in keys)
print("  速い:", big[:4]); print("  遅い:", big[-4:])
