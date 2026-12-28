#!/usr/bin/env python3
"""カットの後の LP から、部品を 2 つ以上またぐ行を外すと、下界の伸びがどれだけ残るか。python3 keepcut.py <前処理の後の MPS> <カットの後の MPS>"""
import sys, numpy as np
from collections import Counter
import bdlib as b, benders as B
f, g = sys.argv[1:3]; I = b.int_names(f); P, Q = b.read(f), b.read(g, I); val = lambda R: (lambda h: h.getInfo().objective_function_value + R["off"])(B.full(R, solver="simplex")[0])
assert P["A"].shape[1] == Q["A"].shape[1] and (P["int"] == Q["int"]).all(), "列がそろわない"
cc, k, _ = b.split(P); lab = np.full(len(P["int"]), -1); lab[~P["int"]] = cc; A = Q["A"].tocsr()
t = np.array([len(set(lab[A.indices[A.indptr[i]:A.indptr[i + 1]]].tolist()) - {-1}) for i in range(A.shape[0])])
def sub(K): return dict(Q, A=A[K].tocsc(), rl=Q["rl"][K], ru=Q["ru"][K])
z0, z1, z2 = val(P), val(Q), val(sub(t <= 1)); 
if len(sys.argv) > 3:  # またぐ行を外した LP を書く (列の名前は保つ)
    h = b.quiet(); h.readModel(g); lp = h.getLp(); act = b.read(g, I); m0 = lp.num_row_
    M = B.sp.csc_matrix((np.array(lp.a_matrix_.value_), np.array(lp.a_matrix_.index_), np.array(lp.a_matrix_.start_)), shape=(m0, lp.num_col_)).tocsr(); L = {v: lab[i] for i, v in enumerate([v for v, a, c in zip(lp.col_names_, lp.col_lower_, lp.col_upper_) if c - a > 1e-12])}
    N = [L.get(v, -1) for v in lp.col_names_]; bad = [i for i in range(m0) if len({N[j] for j in M.indices[M.indptr[i]:M.indptr[i + 1]]} - {-1}) > 1]
    h.deleteRows(len(bad), np.array(bad, np.int32)); h.writeModel(sys.argv[3])
print(sys.argv[1].split("/")[-1], "またぐ部品の数ごとの行", sorted(Counter(t.tolist()).items()), f"根 {z0:.6g} カット後 {z1:.6g} またぐ行を外す {z2:.6g} 残る割合 {(z2 - z0) / (z1 - z0) if z1 > z0 + 1e-9 else float('nan'):.3f}")
