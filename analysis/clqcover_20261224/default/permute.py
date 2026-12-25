"""行と列の並びを混ぜた MPS を書く (問題は同じ)。python3 permute.py 元.mps 出力の置き場 種..."""
import random, sys, highspy, numpy as np
from pathlib import Path
src, out = Path(sys.argv[1]), Path(sys.argv[2])
h = highspy.Highs(); h.setOptionValue("output_flag", False); assert h.readModel(str(src)) != highspy.HighsStatus.kError
l = h.getLp(); n, m = l.num_col_, l.num_row_; st, ix, vl = map(np.array, (l.a_matrix_.start_, l.a_matrix_.index_, l.a_matrix_.value_)); assert l.a_matrix_.format_ == highspy.MatrixFormat.kColwise
integ = list(l.integrality_)
for s in map(int, sys.argv[3:]):
    r = random.Random(s); cp = list(range(n)); rp = list(range(m)); r.shuffle(cp); r.shuffle(rp); inv = np.empty(m, int); inv[rp] = range(m)
    q = highspy.HighsLp(); q.num_col_, q.num_row_ = n, m; q.sense_ = l.sense_; q.offset_ = l.offset_
    for a in ("col_cost_", "col_lower_", "col_upper_"): setattr(q, a, np.array(getattr(l, a))[cp])
    for a in ("row_lower_", "row_upper_"): setattr(q, a, np.array(getattr(l, a))[rp])
    q.integrality_ = [integ[j] for j in cp]
    S, I, V = [0], [], []
    for j in cp:
        e = sorted((int(inv[ix[k]]), float(vl[k])) for k in range(st[j], st[j + 1])); I += [x[0] for x in e]; V += [x[1] for x in e]; S.append(len(I))
    q.a_matrix_.format_ = highspy.MatrixFormat.kColwise; q.a_matrix_.start_, q.a_matrix_.index_, q.a_matrix_.value_ = np.array(S), np.array(I), np.array(V)
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.passModel(q); g.writeModel(str(out / f"{src.stem}_p{s}.mps"))
