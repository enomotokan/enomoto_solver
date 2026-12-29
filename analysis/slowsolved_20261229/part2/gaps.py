"""ログ (各行の頭に秒) の行と行の間があいた所を、間の長い順に出す: python gaps.py ログ.gz [出す数=25] [秒の始め 終わり]。区間の名前は、間の後の行 (その行を出すまでの仕事) と前の行。"""
import gzip, re, sys
L = [(float(m[1]), m[2]) for l in gzip.open(sys.argv[1], "rt", errors="replace") if (m := re.match(r"\[ *([\d.]+)\] (.*)", l))]
k = int(sys.argv[2]) if len(sys.argv) > 2 else 25; a, b = (float(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else (0, 1e9)
G = [(y[0] - x[0], x, y) for x, y in zip(L, L[1:]) if a <= x[0] < b]; top = sorted(G, key=lambda g: -g[0])[:k]
print(f"行間の和 {sum(g[0] for g in G):.1f} 秒、うち上位 {k} 本 {sum(g[0] for g in top):.1f} 秒")
for d, x, y in sorted(top, key=lambda g: g[1][0]): print(f"{x[0]:8.2f} +{d:6.2f} | {x[1][:110]}\n                 -> {y[1][:150]}")
