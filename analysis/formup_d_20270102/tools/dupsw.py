"""同じ役の 0-1 の組を 1 本にまとめる (huahum 型)。python3 dupsw.py MPS out.mps
条件: 0-1 の列 a・b の目的が 0 で、a の出る行と b の出る行が 1 対 1 に対応し、対応する行は a と b の係数・右辺・ほかの列と係数が同じ (ほかの列に 0-1 があってもよい)。
このとき (a, b) の値が違う解は、a と b を同じ値にした解に負けない側が必ずある (行ごとに、係数の符号から「緩い側」が決まり、全部の行で同じ側なら)。ここでは係数が全部同じ符号の向きの組 (行の左辺 ≤ 右辺で、係数 c・c) だけを扱い、
a = b にしても最適解が 1 つ残ることを、行ごとの (min / max) で確かめる: 行 r で係数 c < 0 なら行は 240 min(a,b) 側、c > 0 なら max 側。全行がどちらかに決まれば (a,b) を (1,1) か (0,0) にした方が、全部の行で緩いか同じ… とは限らないので、
組ごとに 4 通りの (a,b) で行の右辺の実効値を比べ、(1,0)・(0,1) が (0,0) か (1,1) のどちらかに全行で負ける (右辺が小さいか同じ) ことを確かめてから、b を a に置き換える。"""
import sys, numpy as np, scipy.sparse as sp
from lib import *
VERB = True
def merge(m):
  A = m['A'].tocsr(); C = m['A'].tocsc(); n = len(m['c'])
  B = [j for j in range(n) if m['I'][j] and m['lb'][j] == 0 and m['ub'][j] == 1]
  sgn = lambda j: (m['c'][j] > 0, m['c'][j] < 0)
  # 行の残りの鍵: 列ごとの乱数の重みと係数の足し算の hash (行全体 − 自分の項)。候補は後で誤差なしで確かめる
  MOD = (1 << 61) - 1; rng = np.random.default_rng(12345); W = [int(x) for x in rng.integers(1, MOD, n)]
  hv = lambda k, a: (W[k] * (hash(float(a)) % MOD + 1)) % MOD
  H = {sg: [sum(hv(k, sg * a) for k, a in zip(A.indices[A.indptr[i]:A.indptr[i+1]], A.data[A.indptr[i]:A.indptr[i+1]])) % MOD for i in range(A.shape[0])] for sg in (1.0, -1.0)}
  def rest(i, j, sg):
      s, e = A.indptr[i:i+2]; return sorted((int(k), sg * a) for k, a in zip(A.indices[s:e], A.data[s:e]) if k != j)
  def sig(j):
      """列 j の行ごとに (行, ≤ に直した j の係数, (残りの hash, 向き), −INF, ≤ に直した右辺)。両側の行があれば None"""
      out = []
      for i, v in zip(C.indices[C.indptr[j]:C.indptr[j+1]], C.data[C.indptr[j]:C.indptr[j+1]]):
          if m['rl'][i] > -INF and m['ru'][i] < INF: return None
          sg = 1.0 if m['rl'][i] == -INF else -1.0
          out.append((int(i), sg * v, ((H[sg][i] - hv(j, sg * v)) % MOD, sg), -INF, sg * (m['ru'][i] if sg > 0 else m['rl'][i])))
      return out
  def exact(a, b):
      """a と b の行を鍵で 1 対 1 に組にし、残りが誤差なしで同じかを確かめる"""
      pa = sorted(S[a], key=lambda t: (t[1], t[2][0], t[4])); pb = sorted(S[b], key=lambda t: (t[1], t[2][0], t[4]))
      return len(pa) == len(pb) and all(x[1] == y[1] and x[2][0] == y[2][0] and x[4] == y[4] and rest(x[0], a, x[2][1]) == rest(y[0], b, y[2][1]) for x, y in zip(pa, pb))
  S = {j: sig(j) for j in B}; B = [j for j in B if S[j]]; key = {}
  for j in B: key.setdefault((tuple(sorted((v, F[0], l, u) for _, v, F, l, u in S[j])), sgn(j)), []).append(j)
  sub = {}; drop = set(); c = m['c'].copy()
  G = [g for g in key.values() if len(g) > 1]; gid = {j: k for k, g in enumerate(G) for j in g}
  for k, g in enumerate(G):
      # ほかの組の列が、この組の行の残りに出るなら、この組はまとめない (まとめを 1 つずつ当てたときの条件が崩れないように)
      if any(gid.get(x, k) != k for j in g for i, v, F, l, u in S[j] for x, _ in rest(i, j, 1.0)): continue
      a = g[0]
      for b in g[1:]:
          if not exact(a, b): continue
          # 行は片側 (≤) だけ、と決めて 4 通りを比べる: 行の左辺の a・b 以外は同じなので、a·c + (ほか) ≤ u と b·c + (ほか) ≤ u の 2 行の実効の右辺は u − c·a と u − c·b。
          # (a,b) の実効の右辺の組 = 各「行の型」で min(u − c a, u − c b)。(1,0) の値は、どの型でも (0,0) か (1,1) のどちらかの、同じ側以下であればよい
          ok = all(l == -INF for _, v, F, l, u in S[a])
          if not ok: continue
          r10 = [min(u - v * 1, u - v * 0) for _, v, F, l, u in S[a]]; r00 = [u for _, v, F, l, u in S[a]]; r11 = [u - v for _, v, F, l, u in S[a]]
          if all(x <= y for x, y in zip(r10, r00)) or all(x <= y for x, y in zip(r10, r11)):
              sub[b] = a; drop |= {i for i, *_ in S[b]}; c[a] += c[b]
  if VERB: print('0-1 (片側の行だけ)', len(B), 'まとめた', len(sub), '外した行', len(drop))
  keep = [i for i in range(A.shape[0]) if i not in drop]; cols = [j for j in range(n) if j not in sub]
  q = dict(m); q['A'] = A[keep][:, cols].tocsc(); q['rl'] = m['rl'][keep]; q['ru'] = m['ru'][keep]
  for k in ('lb', 'ub', 'I'): q[k] = m[k][cols]
  q['c'] = c[cols]
  q['cn'] = [m['cn'][j] for j in cols] if m.get('cn') else None; q['rn'] = None
  return q, sub
if __name__ == '__main__':
    m = hpre(read(sys.argv[1])); q, sub = merge(m)
    print('LP 前', lp(m)[0], '後', lp(q)[0]); write(q, sys.argv[2])
