"""cnt.sh のログから、基底なしの根の LP より手間のかかった「基底からの LP」を問題ごとに数える"""
import gzip, glob, re, os
rows = []; N = 0
for f in sorted(glob.glob("logs/cnt/*.gz")):
    N += 1; t = gzip.open(f, "rt").read(); p = os.path.basename(f)[:-7]
    w = [(int(a), float(k), float(s), float(b), st) for a, k, s, b, st in re.findall(r"LPLONG warm m \d+ iters (\d+) tick ([\d.]+) secs ([\d.]+) base ([\d.]+) status (\w+)", t)]
    c = re.search(r"LPLONG cold m (\d+) iters (\d+) tick [\d.]+ secs ([\d.]+)", t)
    if w: rows.append((sum(s for _, _, s, _, _ in w), sum(max(0, s * (1 - b / k)) for _, k, s, b, _ in w), len(w), max(w, key=lambda x: x[2]), c.groups() if c else None, p))
rows.sort(reverse=True); print(f"{N} 問中 {len(rows)} 問で超過の LP あり、秒の合計 {sum(r[0] for r in rows):.0f}、超過分 {sum(r[1] for r in rows):.0f}")
print("問題 | 本数 | 秒 | 基底なしを超えた秒 | 一番長い LP (反復・秒・基底なしの比・状態) | 根の LP (行・反復・秒)")
for s, e, n, m, c, p in rows[:30]: print(f"{p} | {n} | {s:.1f} | {e:.1f} | {m[0]}・{m[2]:.1f}・{m[1]/max(m[3],1e-9):.1f} 倍・{m[4]} | {'・'.join(c) if c else '-'}")
