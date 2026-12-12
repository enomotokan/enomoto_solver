"""HiGHS の単体表の書き出し (HIGHS_DUMP_TAB) の LP に、HiGHS のカットと当方のカット (tabcmp の ENOMOTO_TABCMP_OUT) を足して LP の値を比べる。
python lpcmp.py 書き出し 当方のカット"""
import sys, numpy as np, highspy
dump, ours = sys.argv[1], sys.argv[2]
cols, rows, rnz, hcuts = [], [], {}, []
for line in open(dump):
    t = line.split()
    if t[0] == "TAB": n, m, obj = int(t[1]), int(t[2]), float(t[4])
    elif t[0] == "COL": cols.append((float(t[3]), float(t[4]), int(t[5]), float(t[6])))
    elif t[0] == "ROW": rows.append((float(t[3]), float(t[4])))
    elif t[0] == "RNZ": rnz[int(t[1])] = [(int(t[3 + 2 * q]), float(t[4 + 2 * q])) for q in range(int(t[2]))]
    elif t[0] == "C" and t[1] == "1":
        k = int(t[4]); hcuts.append((float(t[3]), [(int(t[5 + 2 * q]), float(t[6 + 2 * q])) for q in range(k)]))
ocuts = []
for line in open(ours):
    t = line.split(); k = int(t[3]); ocuts.append((float(t[2]), [(int(t[4 + 2 * q]), float(t[5 + 2 * q])) for q in range(k)]))
def build(extra):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    lo = np.array([c[0] for c in cols]); up = np.array([c[1] for c in cols]); cost = np.array([c[3] for c in cols])
    h.addVars(n, lo, up); h.changeColsCost(n, np.arange(n, dtype=np.int32), cost)
    for i in range(m):
        r = rnz[i]; h.addRow(rows[i][0], rows[i][1], len(r), np.array([j for j, _ in r], dtype=np.int32), np.array([a for _, a in r]))
    for rhs, c in extra:
        h.addRow(-highspy.kHighsInf, rhs, len(c), np.array([j for j, _ in c], dtype=np.int32), np.array([a for _, a in c]))
    h.run(); return h.getInfo().objective_function_value
base = build([])
print(f"dump obj {obj:.10f} LP {base:.10f}")
print(f"+ HiGHS {len(hcuts)} cuts: {build(hcuts) - base:+.6e}")
print(f"+ ours {len(ocuts)} cuts: {build(ocuts) - base:+.6e}")
print(f"+ both: {build(hcuts + ocuts) - base:+.6e}")
if len(sys.argv) > 3:
    # 1 本ずつ: 基底の行の番号ごとに、HiGHS のカットと当方のカットを 1 本だけ足した LP の上がり
    import collections
    hk = []
    k = -1
    for line in open(dump):
        t = line.split()
        if t[0] == "B": k += 1
        elif t[0] == "C" and t[1] == "1":
            hk.append((k, float(t[3]), [(int(t[5 + 2 * q]), float(t[6 + 2 * q])) for q in range(int(t[4]))]))
    ok = []
    for line in open(ours):
        t = line.split(); ok.append((int(t[1]), float(t[2]), [(int(t[4 + 2 * q]), float(t[5 + 2 * q])) for q in range(int(t[3]))]))
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    lo = np.array([c[0] for c in cols]); up = np.array([c[1] for c in cols]); cost = np.array([c[3] for c in cols])
    h.addVars(n, lo, up); h.changeColsCost(n, np.arange(n, dtype=np.int32), cost)
    for i in range(m):
        r = rnz[i]; h.addRow(rows[i][0], rows[i][1], len(r), np.array([j for j, _ in r], dtype=np.int32), np.array([a for _, a in r]))
    h.run(); b0 = h.getInfo().objective_function_value
    def gain(rhs, c):
        h.addRow(-highspy.kHighsInf, rhs, len(c), np.array([j for j, _ in c], dtype=np.int32), np.array([a for _, a in c]))
        h.run(); g = h.getInfo().objective_function_value - b0
        h.deleteRows(1, np.array([m], dtype=np.int32)); h.run(); return g
    xs = None
    lim = int(sys.argv[3])
    byk_h = collections.defaultdict(list); byk_o = collections.defaultdict(list)
    for kk, rhs, c in hk[:lim]: byk_h[kk].append((gain(rhs, c), len(c)))
    ks = set(byk_h)
    for kk, rhs, c in ok:
        if kk in ks: byk_o[kk].append((gain(rhs, c), len(c)))
    for kk in sorted(ks): print("base", kk, "highs", byk_h[kk], "ours", byk_o[kk])
