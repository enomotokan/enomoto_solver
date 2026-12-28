#!/usr/bin/env python3
"""数え: 前処理の後の問題で、整数を固定すると連続の部分がいくつの部品に分かれるか。python3 count.py <前処理の後の MPS のディレクトリ> → count.jsonl (済んだ問題は飛ばす)
値を持つ部品 = 行を 1 本以上持つ連続の部品 (行のない連続の列は除く)。shape = (行, 列, 部品につながる整数の列) の組ごとの数の多い順。
ufl = 部品の行が「Σ y = 1 (または ≥ 1) が 1 本と、y_i ≤ x_i の形だけ」の数 (閉じた形で解ける施設配置)"""
import json, sys
from collections import Counter
from pathlib import Path
import numpy as np
import bdlib as b
D = Path(__file__).parent; out = D / "count.jsonl"
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()


def one(f):
    P = b.read(f); cc, k, rc = b.split(P); I = P["int"]; A = P["A"].tocsr(); B, X = A[:, ~I].tocsr(), A[:, I].tocsr()
    nc = np.bincount(cc, minlength=k); nr = np.bincount(rc[rc >= 0], minlength=k); rows = [[] for _ in range(k)]
    for i in np.flatnonzero(rc >= 0): rows[rc[i]].append(i)
    sh, ufl, lk = Counter(), 0, set()
    for q in range(k):
        if not nr[q]: continue
        R = rows[q]; XI = set(X[R].indices.tolist()); lk |= XI; sh[(len(R), int(nc[q]), len(XI))] += 1
        full = [i for i in R if X.indptr[i + 1] == X.indptr[i]]; link = [i for i in R if X.indptr[i + 1] - X.indptr[i] == 1 and B.indptr[i + 1] - B.indptr[i] == 1]
        ufl += len(full) == 1 and len(link) == len(R) - 1 and B.indptr[full[0] + 1] - B.indptr[full[0]] == nc[q] and np.ptp(B[full[0]].data) < 1e-9
    v = nr > 0; cn = int(nc[v].sum())
    return dict(problem=f.name.split(".mps")[0], n=len(I), m=A.shape[0], nnz=int(A.nnz), ints=int(I.sum()), cont=int((~I).sum()), comps=int(v.sum()), cont_in=cn,
                biggest=float(nc[v].max() / cn) if cn else 0.0, link_ints=len(lk), pure_int_rows=int((rc < 0).sum()), ufl=int(ufl), shapes=[[*s, c] for s, c in sh.most_common(4)])


if __name__ == "__main__":
    for f in sorted(Path(sys.argv[1]).glob("*.mps*")):
        p = f.name.split(".mps")[0]
        if p in done: continue
        try: r = one(f)
        except Exception as e: r = dict(problem=p, error=repr(e)[:200])
        with open(out, "a") as o: o.write(json.dumps(r) + "\n")
        print(r, flush=True)
