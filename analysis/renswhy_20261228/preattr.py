"""8 節: 当方だけに残った列・行を、HiGHS の規則に割り当てる。規則 k を切ると HiGHS にも残る列・行を、規則 k で消えたものとみる
(規則どうしの連鎖があるので、1 つの列が 2 つ以上の規則に数わることがある)。
使い方: python3 preattr.py 問題 (入力は /home/user/rw_sub/<問題>/h1.mps、hpre の出力は /home/user/rw_pre/<問題>/hp/、当方は ours_def.mps)"""
import sys, collections
sys.argv = [sys.argv[0]] + sys.argv[1:]
P = sys.argv[1]; D = f"/home/user/rw_pre/{P}"
RN = {}
for l in open(f"{D}/hp/hpre.txt"):
    t = l.split(); k = int(t[2]); RN[k] = " ".join(t[3:t.index("rows")])
def mp(k):
    c, r = set(), set()
    for l in open(f"{D}/hp/r_{k}.map"):
        a, _, o = l.split(); (c if a == "c" else r).add(int(o))
    return c, r
# 当方の残った列 (固定でなく行に現れる) と行。当方の行は番号を振り直すので、行は「元の行の数」だけ比べる
sec = None; cols = {}; bnd = {}; integ = False; rows = {}
for l in open(f"{D}/ours_def.mps"):
    if not l.startswith(' '): sec = l.split()[0] if l.strip() else sec; continue
    t = l.split()
    if sec == 'ROWS': rows[t[1]] = t[0]
    elif sec == 'COLUMNS':
        if 'MARKER' in l: continue
        cols.setdefault(t[0], []).extend(t[k] for k in range(1, len(t) - 1, 2))
    elif sec == 'BOUNDS':
        b = bnd.setdefault(t[2], [0.0, float('inf')]); v = float(t[3]) if len(t) > 3 else None
        if t[0] == 'UP': b[1] = v
        elif t[0] == 'LO': b[0] = v
        elif t[0] == 'FX': b[0] = b[1] = v
ours = {int(n[1:]) for n, rs in cols.items() if any(rows.get(r) != 'N' for r in rs) and (lambda b: b[1] > b[0] + 1e-9)(bnd.get(n, [0, float('inf')]))}
c0, r0 = mp(-1)
A = ours - c0; B = c0 - ours
print(f"{P}: HiGHS 列 {len(c0)} 行 {len(r0)}、当方 列 {len(ours)} 行 {sum(v != 'N' for v in rows.values())}、当方だけの列 {len(A)}、HiGHS だけの列 {len(B)}")
for k in sorted(RN):
    if k < 0: continue
    ck, rk = mp(k)
    back = (ck - c0) & A
    if len(ck - c0) or len(rk - r0):
        print(f"  規則 {k:2d} {RN[k]:28s} 切ると HiGHS に増える 列 {len(ck - c0):5d} 行 {len(rk - r0):5d}、うち当方だけの列 {len(back):5d}  例 {sorted(back)[:6]}")
open(f"{D}/only_ours_cols.txt", "w").write("\n".join(map(str, sorted(A))) + "\n")
