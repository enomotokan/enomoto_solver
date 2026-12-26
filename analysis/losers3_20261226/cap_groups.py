"""cap.tsv を問題ごとにまとめる: python3 cap_groups.py > cap_groups.txt。ファイル名の t の後が 1・4 以外 (秒など) はスレッド不明とする"""
import collections
from pathlib import Path
P = collections.defaultdict(lambda: [0, 0, 0, 0, 0, set()])
for l in list(open(Path(__file__).with_name("cap.tsv")))[1:]:
    n, t, *v = l.rstrip("\n").split("\t"); k = P[n]
    for i in range(5): k[i] += int(v[i])
    k[5].add(t if t in "14" else "?")
G = [("止まった回の半分以上が 0 ノード (サブ MIP の根の途中)", lambda k: 2 * k[3] >= k[2]), ("半分より多くが木に入ってから", lambda k: 2 * k[3] < k[2])]
for h, c in G:
    S = [(n, k) for n, k in P.items() if c(k)]; print(f"## {h}: {len(S)} 問 — 問題 (止まったログ/ログ、スレッド、解ありで止まった回/止まった回)")
    for n, k in sorted(S, key=lambda x: (-x[1][1] / x[1][0], x[0])): print(f"{n} ({k[1]}/{k[0]}, {'・'.join(sorted(k[5]))}, {k[4]}/{k[2]})")
