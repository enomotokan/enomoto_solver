# 使い方: python cuteval.py <MPS> <カットのファイル>... 各ファイルは HiGHS の HIGHS_CUT_DUMP2 か当方の DEBUG_DUMP_CANDS の形。
# LP 緩和に (ファイルごとに) カットを足して解き、目的値と、カットの本数・平均の非零を出す。"H:<file>:<rounds>" で HiGHS のラウンドを選ぶ
import sys, highspy, numpy as np
mps = sys.argv[1]
def load(spec):
    cuts = []
    if spec.startswith('H:'):
        _, f, rr = spec.split(':'); rr = set(int(r) for r in rr.split(','))
        rnd = -1; lines = open(f).read().split('\n'); i = 0
        while i < len(lines):
            l = lines[i]
            if l.startswith('ROUND'): rnd = int(l.split()[1])
            elif l.startswith('CUT'):
                t = l.split(); up = float(t[3]); v = lines[i+1].split(); i += 1
                if rnd in rr: cuts.append(([int(v[k]) for k in range(0, len(v), 2)], [float(v[k]) for k in range(1, len(v), 2)], up))
            i += 1
    else:
        for l in open(spec):
            t = l.split()
            if len(t) < 3: continue
            rhs = float(t[2]); idx = []; val = []
            for kv in t[3:]:
                j, a = kv.split(':'); idx.append(int(j)); val.append(float(a))
            cuts.append((idx, val, rhs))
    return cuts
for spec in sys.argv[2:]:
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.readModel(mps)
    n = h.getNumCol()
    h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kContinuous]*n))
    h.run(); base = h.getInfo().objective_function_value
    cuts = [c for c in load(spec) if all(j < n for j in c[0])]
    bad = len(load(spec)) - len(cuts)
    for idx, val, rhs in cuts:
        h.addRow(-highspy.kHighsInf, rhs, len(idx), np.array(idx, dtype=np.int32), np.array(val))
    h.run(); obj = h.getInfo().objective_function_value
    nnz = np.mean([len(c[0]) for c in cuts]) if cuts else 0
    print(f"{spec.split('/')[-1]}: cuts {len(cuts)} (skipped {bad} with logical cols) mean nnz {nnz:.0f}  LP {base:.6f} -> {obj:.6f}  gain {obj-base:.6f}", flush=True)
