"""根の終わりの LP の分数の散らばり: python3 fracs.py <書き出しの接頭辞 (…_t0)> …。列ごとの min(f, 1−f) を桁で数える。当方の単体表のカットは f が 1e-3 を超える列の行だけを使う (separation.rs の tableau 行)。"""
import sys, json, math, numpy as np, highspy
for pre in sys.argv[1:]:
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(pre + "_pool.mps"); lp = h.getLp(); I = np.array([int(t) for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(lp.num_col_, int); I = I == 1
    h.setOptionValue("solve_relaxation", True); h.run(); x = np.array(h.getSolution().col_value); z = h.getInfo().objective_function_value; f = np.abs(x - np.round(x))[I]; e = [0, 1e-9, 1e-6, 1e-5, 1e-4, 1e-3, 5e-3, 1e-2, 1e-1, .51]
    print(json.dumps(dict(pre=pre.split("/")[-1], z=z, nint=int(I.sum()), frac={f"{a:g}〜{b:g}": int(((f > a) & (f <= b)).sum()) for a, b in zip(e, e[1:])}), ensure_ascii=False), flush=True)
