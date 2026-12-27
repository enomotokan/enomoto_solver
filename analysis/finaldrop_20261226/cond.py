"""働く条件の数え: 抜く列の割合と、見合う回数 T* = (列の数 + 非零) ÷ 抜く列の数 を問題ごとに並べ、見込みの回数 T ごとに何問が残るかを数える。
T* は「写しの手間 (列と非零を 1 回ずつ触る) ÷ 1 回の走査で減る手間 (抜く列 1 本につき 1)」。python3 cond.py 行の記録 res.jsonl [切 入]
行の記録は「<札>_<問題>_s1.log.gz MIP: FINALDROP: restart …」の行。ここでは res.jsonl の RSS (切・入、×1・q1・q2 の平均) も並べる。"""
import json, re, sys, statistics as st
A, B = (sys.argv[3], sys.argv[4]) if len(sys.argv) > 4 else ("fd0", "fd1")
D, R = {}, {}
for l in open(sys.argv[1]):
    m = re.match(r"\w+?_(\S+)_s1\.log\.gz .*restart 0 columns (\d+) -> (\d+) .*rows (\d+), nonzeros (\d+)", l)
    if m: D[m[1]] = tuple(map(int, m.groups()[1:]))
for r in map(json.loads, open(sys.argv[2])): R[r["problem"], r["tag"]] = r["rss_kb"] / 1024
base = sorted({p.split("__")[0] for p, _ in R}); rows = []
for p in base:
    v = [q for q, t in R if t == A and q.split("__")[0] == p and (q, B) in R]
    a, b = st.mean(R[q, A] for q in v), st.mean(R[q, B] for q in v)
    n, k, m, z = D.get(p, (0, 0, 0, 0)); d = n - k
    rows.append((d / n if n else 0, p, n, d, m, z, (n + z) / d if d else float("inf"), a, b))
rows.sort(reverse=True)
print("| 問題 | 列 | 抜く列 | 割合 | 行 | T* | T*÷行 | RSS 切→入 (MB) |\n|---|---|---|---|---|---|---|---|")
for f, p, n, d, m, z, t, a, b in rows:
    print(f"| {p} | {n or '-'} | {d} | {f:.1%} | {m or '-'} | {t:.0f} | {t/m if m else float('inf'):.2f} | {a:.0f}→{b:.0f} ({b-a:+.0f}) |")
print()
for name, ok in [(f"T = 行の数 × {c}", (lambda c: lambda r: r[4] and r[6] <= c * r[4])(c)) for c in (0.01, 0.03, 0.1, 0.3, 1, 3)] + [(f"T = {c}", (lambda c: lambda r: r[6] <= c)(c)) for c in (3, 10, 30, 100, 1000)]:
    s = [r for r in rows if ok(r)]
    print(f"{name}: 残る {len(s)}/{len(rows)}、RSS の差の平均 残る {st.mean(r[8]-r[7] for r in s) if s else 0:+.1f} MB、外れる {st.mean(r[8]-r[7] for r in rows if r not in s) if len(s)<len(rows) else 0:+.1f} MB")
