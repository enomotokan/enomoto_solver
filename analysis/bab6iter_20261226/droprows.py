"""PROPROW の前なら支配で消えたはずの行を手で消した LP を作り、消えた行を何が含むかを数える:
python3 -I droprows.py <PROPROW も拡張も ROWDOM もなし> <PROPROW なし> <拡張なし> <出力.mps>
消す行 = 「どれもなし」にあって「PROPROW なし」(= 拡張の段が支配された行を消した後) にない行を、中身で「拡張なし」の中に探したもの。
拡張なし (PROPROW の書き換えだけ) の LP から消して書く (= 支配の消しを書き換えの前に済ませた形の LP)。"""
import collections, sys, numpy as np, highspy
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); return h
def rows(h):
    lp = h.getLp(); m, n = lp.num_row_, lp.num_col_; st, ix, v = (np.array(x) for x in (lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_)); c = np.repeat(np.arange(n), np.diff(st)); o = np.lexsort((c, ix)); c, v = c[o], v[o]; p = np.concatenate([[0], np.cumsum(np.bincount(ix, minlength=m))])
    L, U = lp.row_lower_, lp.row_upper_; key, raw = [], []
    for i in range(m):
        a, w, l, u = c[p[i]:p[i+1]], v[p[i]:p[i+1]], L[i], U[i]
        if len(w) and w[0] < 0: w, l, u = -w, -u, -l
        key.append((a.tobytes(), np.round(w, 9).tobytes(), round(l, 9), round(u, 9))); raw.append((a, w, l, u))
    return key, raw
both, no, base = (load(f) for f in sys.argv[1:4]); (kb, rb), (kn, rn), (k0, r0) = rows(both), rows(no), rows(base); P = lambda *a: print(*a, file=sys.stderr)
S, B = set(kn), set(k0); gone = [i for i in range(len(kb)) if kb[i] not in S]; g = {kb[i] for i in gone}; d = [i for i in range(len(k0)) if k0[i] in g]
P("支配で消えた行", len(gone), "書き換えの後にも同じ形で残る", len(d), "等式", sum(rb[i][2] == rb[i][3] for i in gone), "長さ", np.percentile([len(rb[i][0]) for i in gone], [0, 25, 50, 75, 100]) if gone else "")
# 行を文字の集合 (係数 ±1、右辺 1 - 負の数) にして、消えた行を含む行を探す
def lits(r):
    a, w, l, u = r; ng = int((w < 0).sum())
    if len(a) == 0 or not np.all(np.abs(w) == 1): return None
    if u == 1 - ng: return frozenset((2 * a + (w < 0)).tolist())
    ps = len(a) - ng
    return frozenset((2 * a + (w > 0)).tolist()) if -l == 1 - ps else None
bylit = collections.defaultdict(list); T = {}
for i, r in enumerate(rb):
    t = lits(r)
    if t is not None and kb[i] not in g:
        T[i] = t
        for x in t: bylit[x].append(i)
D = collections.Counter(); none = 0
for i in gone:
    t = lits(rb[i]); s = [j for j in bylit[min(t, key=lambda x: len(bylit[x]))] if t <= T[j]] if t else []
    if s: D[s[0]] += 1
    else: none += 1
P("含む行", len(D), "本 (等式", sum(rb[j][2] == rb[j][3] for j in D), ") 長さの中央", np.median([len(rb[j][0]) for j in D]) if D else "-", "のうち書き換わった行", sum(kb[j] not in B for j in D), "見つからない", none)
P("書き換わった行", sum(k not in B for k in kb), "長さの中央 前", np.median([len(rb[i][0]) for i in range(len(kb)) if kb[i] not in B]) if any(k not in B for k in kb) else "-")
if len(sys.argv) > 4:
    base.deleteRows(len(d), np.array(d, dtype=np.int32)); base.writeModel(sys.argv[4])
