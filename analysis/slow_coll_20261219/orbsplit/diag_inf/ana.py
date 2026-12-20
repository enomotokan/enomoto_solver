"""ORBINF の行 (伝播で実行不能になった葉の段と分枝の経路) を、オービトープの行列 (orb.jsonl、ORBDUMP) の位置で数える:
python ana.py <ログ> <orb.jsonl>"""
import json, re, sys
from collections import Counter
log, orbf = sys.argv[1], sys.argv[2]
orbs = [json.loads(l) for l in open(orbf)]
o = orbs[-1]  # 最後の求解のもの (B+A の回)
pos = {}
for i, row in enumerate(o["rows"]):
    for c, j in enumerate(row):
        pos[j] = (i, c)
ncol = len(o["rows"][0]); nrow = len(o["rows"])
pk = o["row_packing"]
st = Counter(); last = Counter(); lastcol = Counter(); inorb = Counter(); seq = Counter(); prevdir = Counter()
for l in open(log, errors="replace"):
    m = re.search(r"ORBINF (\S+) (\d+) ?(.*)$", l)
    if not m:
        continue
    stage, depth, path = m.group(1), int(m.group(2)), m.group(3).split()
    st[stage] += 1
    if stage != "p_orb" or not path:
        continue
    b = path[-1]; j = int(b[:-1]); d = b[-1]
    if j in pos:
        i, c = pos[j]
        inorb["in"] += 1
        last[(d, "packing" if pk[i] else "nonpacking")] += 1
        lastcol[(d, "c0" if c == 0 else ("last" if c == ncol - 1 else "mid"))] += 1
        # 同じ行の、経路の前の分枝 (同じ行で 1 が立っている列との位置関係)
        prev = [(int(x[:-1]), x[-1]) for x in path[:-1] if int(x[:-1]) in pos and pos[int(x[:-1])][0] == i]
        prevdir[(d, "同じ行に前の分枝あり" if prev else "同じ行に前の分枝なし")] += 1
    else:
        inorb["out"] += 1
print("段", dict(st))
print("p_orb の最後の分枝の列がオービトープにあるか", dict(inorb))
print("最後の分枝 (向き u=1 側・d=0 側, 行の種類)", dict(last))
print("最後の分枝 (向き, 列の位置: 最左 c0・中・最右)", dict(lastcol))
print("最後の分枝 (向き, 同じ行の前の分枝)", dict(prevdir))
print("オービトープ", nrow, "x", ncol, "packing 行", sum(pk))
