"""chromaticindex の MPS から辺彩色のグラフを読み、局所の形を数える (README の 1 節)。
使い方: python analysis/deep_chromatic_20261203/graph.py 問題名
"""
import collections
import re
import sys

name = sys.argv[1] if len(sys.argv) > 1 else "chromaticindex512-7"
edges = set()
for l in open(f".miplib_cache/{name}.mps"):
    m = re.match(r"\s+x(\d+)_(\d+)_\d", l)
    if m:
        edges.add((int(m.group(1)), int(m.group(2))))
adj = collections.defaultdict(set)
for a, b in edges:
    adj[a].add(b)
    adj[b].add(a)
print("節点", len(adj), "辺", len(edges), "次数", dict(collections.Counter(len(v) for v in adj.values())))


def girth_at(v, lim=8):
    # v を通る最短の閉路の長さ (BFS)
    dist = {v: 0}
    par = {v: None}
    q = collections.deque([v])
    best = 99
    while q:
        u = q.popleft()
        for w in adj[u]:
            if w == par[u]:
                continue
            if w in dist:
                best = min(best, dist[u] + dist[w] + 1)
            else:
                dist[w] = dist[u] + 1
                par[w] = u
                if dist[w] < lim:
                    q.append(w)
    return best


g = collections.Counter(girth_at(v) for v in list(adj)[:2000])
print("節点を通る最短の閉路の長さ (先頭 2000 節点)", dict(sorted(g.items())))
# 小さい 3 辺の切断 (奇数の側): 半径 2 の球の中で、外へ出る辺が 3 本の節点の集合を探す
small = collections.Counter()
for v in list(adj)[:2000]:
    ball = {v} | adj[v]
    ball |= {x for u in adj[v] for x in adj[u]}
    out = sum(1 for u in ball for w in adj[u] if w not in ball)
    small[(len(ball), out)] += 1
print("半径 2 の球の (節点の数, 外へ出る辺の数)", dict(small.most_common(6)))
# 節点の番号の並びと塊 (番号の近い節点どうしの辺の割合)
near = sum(1 for a, b in edges if abs(a - b) < 16)
print("番号の差 16 未満の辺", near, "/", len(edges))
