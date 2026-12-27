"""waihi の害を切り分ける LP を作る: python3 -I waihisplit.py <PROPROW なしの LP.mps> <出力の置き場>
負荷の行 (等式でない長い行) ごとに、列が一番重なる等式を探し、行 + c × 等式 を作る。c の選び方で腕を分ける (どの腕も実行可能な点の集合と LP の値は同じ):
 mode 消える列の一番多い c (PROPROW と同じ選び方、符号は混ざる)   mode25・mode50 その 1/4・半分の行だけ
 min  -最小の係数 (符号はそろったまま、消える列は少ない)   max -最大の係数 (全部負にそろう)   med -中央値 (混ざる、ほぼ消えない)
 pos  +mode の大きさ (全部正のまま、右辺は 0 でなくなる)   tiny -最小の係数の半分 (符号も非零も変えない)
標準エラーに、行の数・非零の増減・符号の混ざった行の数を出す。"""
import collections, sys, numpy as np, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
st, ix, v = (np.array(x) for x in (lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_)); c = np.repeat(np.arange(n), np.diff(st)); o = np.lexsort((c, ix)); c, v = c[o], v[o]; p = np.concatenate([[0], np.cumsum(np.bincount(ix, minlength=m))]); L, U = np.array(lp.row_lower_), np.array(lp.row_upper_)
row = lambda i: dict(zip(c[p[i]:p[i+1]].tolist(), v[p[i]:p[i+1]].tolist()))
ln = np.diff(p); eq = [i for i in range(m) if L[i] == U[i] and ln[i] >= 100]; load = [i for i in range(m) if L[i] != U[i] and ln[i] == 575]
incol = collections.defaultdict(list)
for e in eq:
    for j in row(e): incol[j].append(e)
pair = {}
for i in load:
    k = collections.Counter(e for j in row(i) for e in incol[j]); e, q = k.most_common(1)[0]; pair[i] = e
    if i == load[0]: print("例 行", i, "等式", e, "重なり", q, "等式の長さ", ln[e], "等式の係数", collections.Counter(row(e).values()), "範囲", L[e], file=sys.stderr)
print("負荷の行", len(load), "長い等式", len(eq), "使う等式", len(set(pair.values())), file=sys.stderr)
def make(name, f, every=1):
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.passModel(lp); dn = mix = 0
    for i in load[::every]:
        r, e = row(i), row(pair[i]); sh = [r[j] / e[j] for j in r if j in e and e[j] == 1]; s = f(np.array(sh)); q = dict(r)
        for j, a in e.items(): q[j] = q.get(j, 0) + s * a
        q = {j: x for j, x in q.items() if abs(x) > 1e-9}
        for j in set(r) | set(q): g.changeCoeff(i, j, q.get(j, 0.0))
        g.changeRowBounds(i, L[i] + s * L[pair[i]], U[i] + s * L[pair[i]]); dn += len(q) - len(r); w = [x for j, x in q.items() if j in e]; mix += min(w) < 0 < max(w)
    g.writeModel(f"{sys.argv[2]}/{name}.mps"); print(f"{name}: 行 {len(load[::every])} 非零 {dn:+d} 符号の混ざった行 {mix}", file=sys.stderr)
mode = lambda a: -collections.Counter(np.round(a, 9)).most_common(1)[0][0]
make("mode", mode); make("mode50", mode, 2); make("mode25", mode, 4); make("min", lambda a: -a.min()); make("max", lambda a: -a.max()); make("med", lambda a: -np.median(a)); make("pos", lambda a: -mode(a)); make("tiny", lambda a: -a.min() / 2)
