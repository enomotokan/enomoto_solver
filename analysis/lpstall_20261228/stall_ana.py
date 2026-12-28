"""cnt.sh のログから、値が動かないのに手間が基底なしの根の LP (行数の比で縮めた手間) を超えた「基底からの LP」(根のカットの周回・節点) を数える。
動かない = 相対 1e-9 以下。最適で終わった LP だけ。打ち切られた LP は前後の値が同じに見えるので別に数える"""
import gzip, glob, re, os, collections
A = collections.defaultdict(list); B = collections.defaultdict(list); ratio = collections.defaultdict(list)
for f in sorted(glob.glob("logs/cnt/*.gz")):
    p = os.path.basename(f)[:-7]; t = gzip.open(f, "rt").read(); prev = None; sw = "LPSCALE: heavy" in t
    for m in re.finditer(r"^LPLONG warm m (\d+) iters (\d+) tick ([\d.]+) secs ([\d.]+) base ([\d.]+) status (\w+) obj (\S+) -> (\S+)", t, re.M):
        it, k, s, b, st, o0, o1 = int(m[2]), float(m[3]), float(m[4]), float(m[5]), m[6], float(m[7]), float(m[8])
        if st == "Optimal" and abs(o1 - o0) <= 1e-9 * max(1, abs(o0)): A[p].append((s, it, k / max(b, 1e-9)))
        elif st in ("TimeLimit", "IterationLimit", "Error"): B[p].append((s, it, k / max(b, 1e-9), st))
    r = [(int(a), int(b)) for a, b in re.findall(r"^MIP: cut round (\d+): \d+ cuts .*?LP (\d+) iters", t, re.M)]
    for (i, a), (j, b) in zip(r, r[1:]):
        if j == i + 1 and b >= 5 * max(a, 1) and b >= 5000: ratio[p].append((j, a, b))
for n, D in (("値が動かずに最適", A), ("打ち切り・破綻", B)):
    q = sorted(((sum(x[0] for x in v), len(v), max(v), p) for p, v in D.items()), reverse=True)
    print(f"{n}: {len(q)} 問、{sum(x[1] for x in q)} 本、{sum(x[0] for x in q):.0f} 秒、1 秒以上 {sum(x[0] >= 1 for x in q)} 問")
    for s, c, mx, p in q[:12]: print(f"  {p} | {c} 本 | {s:.1f} 秒 | 一番長い LP {mx[0]:.1f} 秒・{mx[1]} 反復・基底なしの {mx[2]:.1f} 倍 {mx[3:] or ''}")
print("カットの周回で反復が前の周の 5 倍以上かつ 5000 以上:", dict(ratio))
