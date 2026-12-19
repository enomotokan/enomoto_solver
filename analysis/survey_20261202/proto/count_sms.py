"""案 8 の数え上げ: 単一機械スケジューリング型の big-M の対 (HiGHS PR #2990 の検出対象に近い形) を問題ごとに数える。
python count_sms.py [mps のディレクトリ]。行が 3 項で、0-1 でない 2 列の係数が +a・−a (同じ大きさで逆向き)、残り 1 列が 0-1 のものを
「順序の行」とし、同じ 0-1 列・同じ 2 列で 2 列の向きが逆の行の組を「対」と数える (s_i − s_j + M y ≥ p_j と s_j − s_i − M y ≥ p_i − M の形)"""
import sys, json
from collections import defaultdict
from pathlib import Path
import highspy
D = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[3] / ".miplib_cache")
out = []
for f in sorted(D.glob("*.mps")):
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    if h.readModel(str(f)) != highspy.HighsStatus.kOk:
        continue
    lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
    a = lp.a_matrix_
    integ = list(lp.integrality_) if len(lp.integrality_) else [highspy.HighsVarType.kContinuous] * n
    lo, up = list(lp.col_lower_), list(lp.col_upper_)
    isbin = [integ[j] != highspy.HighsVarType.kContinuous and lo[j] >= -1e-9 and up[j] <= 1 + 1e-9 for j in range(n)]
    rows = defaultdict(list)
    st, idx, val = list(a.start_), list(a.index_), list(a.value_)
    if a.format_ == highspy.MatrixFormat.kColwise:
        for j in range(n):
            for k in range(st[j], st[j + 1]):
                rows[idx[k]].append((j, val[k]))
    else:
        for i in range(m):
            for k in range(st[i], st[i + 1]):
                rows[i].append((idx[k], val[k]))
    seen = defaultdict(set)
    nord = 0
    for i, r in rows.items():
        if len(r) != 3:
            continue
        b = [(j, v) for j, v in r if isbin[j]]
        s = [(j, v) for j, v in r if not isbin[j]]
        if len(b) != 1 or len(s) != 2 or abs(abs(s[0][1]) - abs(s[1][1])) > 1e-9 * abs(s[0][1]) or s[0][1] * s[1][1] >= 0:
            continue
        nord += 1
        (j1, v1), (j2, v2) = sorted(s)
        seen[(b[0][0], j1, j2)].add(v1 > 0)
    pairs = sum(1 for v in seen.values() if len(v) == 2)
    rec = {"problem": f.stem, "rows": m, "order_rows": nord, "pairs": pairs}
    out.append(rec)
    if pairs:
        print(json.dumps(rec), flush=True)
print(f"# {len(out)} 問中、対のある問題 {sum(1 for r in out if r['pairs'])}、対 10 以上 {sum(1 for r in out if r['pairs'] >= 10)}", flush=True)
