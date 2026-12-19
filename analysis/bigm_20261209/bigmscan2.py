"""大 M の条件つきの式 (0-1 列 y の一方の値で行が冗長になり、他方の値で効く行。y の他に 0-1 でない列を含む) を、元の問題で数えて型に分ける。
analysis/scipgate_20261120/bigmscan.py (0-1 列だけの行) の続き。求解はしない (highspy で読むだけ)。
python analysis/bigm_20261209/bigmscan2.py K NSHARD → analysis/bigm_20261209/scan.jsonl_K (途中から再開できる)

行を片側ずつ Σ c x ≤ b の形にし、0-1 列のうち |c| の最も大きい y について:
- 緩む値 v (c_y > 0 なら 0、c_y < 0 なら 1) と効く値 1 − v。残り (y 以外) の最大の活動量 R を列の境界から出す。
- R が有限で、緩む値で R ≤ b − c_y v (冗長) かつ効く値で R > b − c_y (1 − v) (効く) なら「境界で確かめた大 M」。
  余り b − c_y v − R が正なら M は境界より緩い (係数の締めで縮む分)。
- R が無限 (境界のない列がある) で、|c_y| ≥ 1000 かつ |c_y| ≥ 100 × (ほかの係数の |c| の最大) なら「境界のない大 M」(M を境界で確かめられない)。
型 (残りの 0-1 でない列と 0-1 の列で):
- vub: 残りが 1 列だけ (x ≤ U y、x ≥ L y の形)
- prec: 残りが 0-1 でない 2 列で、係数が逆符号・同じ大きさ (s_i − s_j の順序・時間の式)
- multi: 残りにほかの 0-1 列がある (M(2 − y1 − y2) など)
- gen: そのほか
prec の行は列の対 {i, j} ごとに向き (i が先か j が先か) を集め、両向きがそろう対 (選言の対) の数、その 2 つの y が同じ列か別の列か、
別の列のとき y_ij + y_ji の行 (= 1・≤ 1・≥ 1) があるかを数える。"""
import json, sys
from collections import defaultdict
from pathlib import Path
import highspy, numpy as np
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
L = [x["problem"] for x in json.loads((WT / "analysis/lcgdup_20261208/picked.json").read_text())["picked"]]
B = json.loads((WT / "analysis/rel240c_20261204/problems.json").read_text())["all"]
sets = defaultdict(list)
for s, ps in (("P58", P), ("lcgproof", L), ("miplib240", B)):
    for p in ps: sets[p].append(s)
probs = sorted(sets)

def scan(mps):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(mps))
    lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
    lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_)
    integ = np.array(lp.integrality_) if len(lp.integrality_) else np.zeros(n)
    binc = (integ != 0) & (lo >= 0) & (up <= 1) & (up > lo)
    a = lp.a_matrix_
    st, idx, val = np.array(a.start_), np.array(a.index_), np.array(a.value_)
    if a.format_ == highspy.MatrixFormat.kColwise:
        cols = np.repeat(np.arange(n), np.diff(st)); order = np.argsort(idx, kind="stable")
        ridx, rcol, rval = idx[order], cols[order], val[order]
        rst = np.searchsorted(ridx, np.arange(m + 1))
    else:
        rst, rcol, rval = st, idx, val
    rlo, rup = np.array(lp.row_lower_), np.array(lp.row_upper_)
    cnt = defaultdict(int); nnz = 0; ys = set()
    prec = defaultdict(list)  # {i, j} → [(先の列, y, 緩む値)]
    pairrows = set()  # 0-1 列 2 本の行 (y_a + y_b の対)
    for i in range(m):
        cs, vs = rcol[rst[i]:rst[i + 1]], rval[rst[i]:rst[i + 1]]
        if len(cs) == 2 and binc[cs].all() and np.allclose(vs, vs[0]) and vs[0] != 0:
            pairrows.add(tuple(sorted(int(c) for c in cs)))
        if len(cs) < 2 or binc[cs].all() or not binc[cs].any():
            continue
        hit = False
        for sgn, b in ((1.0, rup[i]), (-1.0, -rlo[i])):
            if hit or not np.isfinite(b) or abs(b) > 1e19:
                continue
            c = sgn * vs
            bi = np.where(binc[cs])[0]
            k = int(bi[np.argmax(np.abs(c[bi]))]); cy = c[k]
            rest = np.delete(np.arange(len(cs)), k)
            cr, colr = c[rest], cs[rest]
            hi = np.where(cr > 0, up[colr], lo[colr])
            R = float(np.sum(cr * hi)) if np.all(np.isfinite(hi)) else np.inf
            v = 0.0 if cy > 0 else 1.0
            b_relax, b_act = b - cy * v, b - cy * (1 - v)
            tol = 1e-9 * max(1.0, abs(b_relax))
            if np.isfinite(R):
                if not (R <= b_relax + tol and R > b_act + tol):
                    continue
                kind = "bnd"
                if b_relax - R > tol * 1e3: cnt["loose"] += 1
            else:
                if not (abs(cy) >= 1000 and abs(cy) >= 100 * np.max(np.abs(cr))):
                    continue
                kind = "unb"
            nb = ~binc[colr]
            if len(rest) == 1: t = "vub"
            elif (~nb).any(): t = "multi"
            elif nb.sum() == 2 and cr[0] * cr[1] < 0 and abs(abs(cr[0]) - abs(cr[1])) <= 1e-9 * abs(cr[0]):
                t = "prec"
                first = int(colr[0] if cr[0] > 0 else colr[1])  # s_first − s_other ≤ … (first が other より前)
                prec[tuple(sorted(int(x) for x in colr))].append((first, int(cs[k]), v))
            else: t = "gen"
            cnt[f"{t}_{kind}"] += 1; cnt["rows"] += 1; nnz += len(cs); ys.add(int(cs[k])); hit = True
    disj = same = other = paired = 0
    for pr, lst in prec.items():
        dirs = {f for f, _, _ in lst}
        if len(dirs) < 2: continue
        disj += 1
        y1 = {y for f, y, _ in lst if f == pr[0]}; y2 = {y for f, y, _ in lst if f == pr[1]}
        if y1 & y2: same += 1
        else:
            other += 1
            if any(tuple(sorted((a_, b_))) in pairrows for a_ in y1 for b_ in y2): paired += 1
    return {"n": int(n), "m": int(m), "nnz": int(len(rval)), "nbin": int(binc.sum()), "nint": int((integ != 0).sum()),
            "bigm_nnz": nnz, "bigm_y": len(ys), **dict(cnt), "prec_pairs": len(prec), "disj_pairs": disj,
            "disj_same_y": same, "disj_two_y": other, "disj_two_y_with_pair_row": paired}

if __name__ == "__main__":
    k, ns = int(sys.argv[1]), int(sys.argv[2])
    OUT = Path(str(D / "scan.jsonl") + f"_{k}")
    done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()
    for p in probs[k::ns]:
        if p in done: continue
        row = {"problem": p, "sets": sets[p]}
        try:
            had = (WT / ".miplib_cache" / f"{p}.mps").exists()
            mps = rb.fetch(p, WT / ".miplib_cache")
            try: row.update(scan(mps))
            finally:
                if not had: mps.unlink()
        except Exception as e:  # noqa: BLE001
            row["error"] = str(e)[:200]
        with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)
