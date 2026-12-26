"""差分の等式の鎖 a_t z_t = a_{t-1} z_{t-1} + Σ… を足し上げた冗長な行を足す (mkagg.py を一般の問題に広げたもの)。
つなぎの列 = 0-1 でない列で、等式の行にちょうど 2 回出るもの。つなぎの列が 2 本以下の等式だけを使い、つながった道 (長さ 3 以上) を鎖とする。
鎖の端から t 行目まで、つなぎの列が消える倍率で足し、z_0 と z_t はその上下限で置き換える。境界だけで冗長な側は落とす。
python3 mkchain.py 一覧.json 出力の場所 → 場所/問題.mps と chain.jsonl"""
import json, sys, numpy as np, highspy
from pathlib import Path
from collections import defaultdict
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb
OUT = Path(sys.argv[2]); OUT.mkdir(exist_ok=True)
for p in json.load(open(sys.argv[1])):
    try: f = rb.fetch(p, ROOT / ".miplib_cache")
    except Exception as e: print(p, "取れない", repr(e)[:80], flush=True); continue
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_; A = lp.a_matrix_
    st, ix, va = np.array(A.start_), np.array(A.index_), np.array(A.value_)
    lo, up, rl, ru = map(np.array, (lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_))
    I = np.array([int(x) for x in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, int); B = (I == 1) & (lo == 0) & (up == 1)
    eq = rl == ru; c = np.repeat(np.arange(n), np.diff(st)); o = np.lexsort((c, ix)); rc, rv = c[o], va[o]; rs = np.searchsorted(ix[o], np.arange(m + 1))
    if len(sys.argv) > 3 and sys.argv[3] == "sub":  # つなぎの列が合計の等式にも出る形 (triptim1): 0-1 でない列が 2 本以下の等式の中だけで数える
        eq = eq & (np.bincount(ix, weights=(~B)[c].astype(float), minlength=m) <= 2)
    ne = np.bincount(c, weights=eq[ix].astype(float), minlength=n); link = ~B & (ne == 2) & (up > lo)
    nl = np.bincount(ix, weights=link[c].astype(float), minlength=m); R = np.nonzero(eq & (nl >= 1) & (nl <= 2))[0]
    row = {int(i): dict(zip(rc[rs[i]:rs[i + 1]].tolist(), rv[rs[i]:rs[i + 1]].tolist())) for i in R}
    ends = defaultdict(list)
    for i in row:
        for j in row[i]:
            if link[j]: ends[j].append(i)
    adj = defaultdict(list)
    for j, e in ends.items():
        if len(e) == 2: adj[e[0]].append((e[1], j)); adj[e[1]].append((e[0], j))
    seen, paths = set(), []
    for i in sorted(row, key=lambda i: len(adj[i])):  # 端 (次数 1 以下) から。輪は最後に任意の所で切れる
        if i in seen: continue
        P, L, cur = [i], [], i; seen.add(i)
        while True:
            nx = [(k, j) for k, j in adj[cur] if k not in seen]
            if not nx: break
            cur, j = nx[0]; seen.add(cur); P.append(cur); L.append(j)
        if len(P) >= 3: paths.append((P, L))
    def act(v):
        a = b = 0.0
        for j, x in v.items():
            a += x * (lo[j] if x > 0 else up[j]); b += x * (up[j] if x > 0 else lo[j])
        return a, b
    k = nz = 0; two = 0; new = []; canc = tot = 0
    for P, L in paths:
        v = dict(row[P[0]]); rhs = float(rl[P[0]]); w = 1.0
        for t in range(1, len(P) + 1):
            if t > 1:
                j = L[t - 2]; w = -v[j] / row[P[t - 1]][j]
                if not 1e-4 < abs(w) < 1e4: break
                for q, x in row[P[t - 1]].items():
                    y = v.get(q, 0.0) + w * x
                    if q in v: canc += 1
                    if abs(y) <= 1e-9 * max(1.0, abs(w * x)): v.pop(q, None)
                    else: v[q] = y
                rhs += w * float(rl[P[t - 1]]); tot += len(row[P[t - 1]])
            if t == 1: continue  # 1 行だけなら元の行と同じ
            z = {q: x for q, x in v.items() if link[q]}; y = {q: x for q, x in v.items() if not link[q]}
            za, zb = act(z); a, b = act(y); l, u = rhs - zb, rhs - za  # l <= y <= u
            e = 1e-7 * max(1.0, abs(rhs)); l = -np.inf if not np.isfinite(l) or a >= l - e else l; u = np.inf if not np.isfinite(u) or b <= u + e else u
            if len(y) < 2 or (l == -np.inf and u == np.inf): continue
            new.append((sorted(y.items()), l, u)); k += 1; nz += len(y); two += np.isfinite(l) and np.isfinite(u)
            if nz > 3_000_000: break
        if nz > 3_000_000: break
    r = dict(p=p, m=m, n=n, nnz=len(va), chains=len(paths), longest=max((len(q[0]) for q in paths), default=0), chrows=sum(len(q[0]) for q in paths), add=k, addnz=nz, cancel=round(canc / max(1, tot), 2))
    if k:
        for y, l, u in new: h.addRow(l, u, len(y), np.array([q for q, _ in y], np.int32), np.array([x for _, x in y]))
        if nz <= 3_000_000: h.writeModel(str(OUT / f"{p}chain.mps"))
    if paths:
        open(Path(__file__).with_name("chain.jsonl"), "a").write(json.dumps(r) + "\n"); print(r, flush=True)
