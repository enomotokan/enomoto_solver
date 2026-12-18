"""時間の添字の検出の試し (閾値なし): 列が重ならない長い行の族 → 族の行のつながりのグラフ → Fiedler ベクトルで並べる → 列へ伝える。
名前の数字を答えにして、並びがどれだけ合うか (Spearman) を見る。使い方: python3 -I tdet.py 問題.mps.gz"""
import gzip, re, sys
from collections import defaultdict
import numpy as np
import os
MODE = os.environ.get("TDET_W", "inv")


def read_mps(f):
    rows, sense, cols, isint, A = [], {}, [], {}, defaultdict(dict)
    sec, intmark = None, False
    for ln in gzip.open(f, 'rt'):
        if not ln.strip() or ln.startswith('*'):
            continue
        if not ln[0].isspace():
            sec = ln.split()[0]
            continue
        t = ln.split()
        if sec == 'ROWS':
            sense[t[1]] = t[0]
            if t[0] != 'N':
                rows.append(t[1])
        elif sec == 'COLUMNS':
            if len(t) >= 3 and t[1] == "'MARKER'":
                intmark = t[2] == "'INTORG'"
                continue
            c = t[0]
            if c not in isint:
                cols.append(c)
                isint[c] = intmark
            for k in range(1, len(t) - 1, 2):
                if sense.get(t[k], 'N') != 'N':
                    A[t[k]][c] = float(t[k + 1])
        elif sec == 'BOUNDS':
            if t[0] in ('BV',):
                isint[t[2]] = True
    return rows, sense, cols, isint, A


def detect(rows, sense, cols, isint, A):
    ci = {c: j for j, c in enumerate(cols)}
    rcols = {r: [ci[c] for c in A[r]] for r in rows}
    col_rows = defaultdict(list)
    for r in rows:
        for j in rcols[r]:
            col_rows[j].append(r)
    # 1. 長い行から順に、列が重ならない行を選ぶ (整数列を含む行だけ)
    order = sorted((r for r in rows if any(isint[cols[j]] for j in rcols[r])), key=lambda r: -len(rcols[r]))
    used, fam = set(), []
    for r in order:
        if len(rcols[r]) < 2:
            break
        if any(j in used for j in rcols[r]):
            continue
        fam.append(r)
        used.update(rcols[r])
    stage = {}
    for k, r in enumerate(fam):
        for j in rcols[r]:
            stage[j] = k
    # 2. 族の行のつながり: 族に入らない行が、2 つ以上の族の行の列を含むとき、その族の行どうしを結ぶ (重み 1/(本数-1))
    n = len(fam)
    W = np.zeros((n, n))
    for r in rows:
        ks = sorted({stage[j] for j in rcols[r] if j in stage})
        if len(ks) >= 2 and r not in fam:
            w = 1.0 if MODE == "count" else 1.0 / (len(ks) - 1)
            for a in range(len(ks)):
                for b in range(a + 1, len(ks)):
                    W[ks[a], ks[b]] += w
                    W[ks[b], ks[a]] += w
    # 列を介したつながりも: 族の行の列が、族の別の行の列と同じ行に出る (上で数えた)。連結成分ごとに Fiedler
    sets = []
    for r in rows:
        ks = sorted({stage[j] for j in rcols[r] if j in stage})
        if len(ks) >= 2 and r not in fam:
            sets.append(ks)
    deg = W.sum(1)
    cands = {}
    if n > 2:
        L = np.diag(deg) - W
        cands['fiedler'] = np.linalg.eigh(L)[1][:, 1]
        dm = 1 / np.sqrt(np.maximum(deg, 1e-12))
        Ln = np.eye(n) - dm[:, None] * W * dm[None, :]
        cands['nfiedler'] = dm * np.linalg.eigh(Ln)[1][:, 1]
        cands['degree'] = deg + 1e-9 * np.arange(n)
    else:
        cands['index'] = np.arange(n).astype(float)
    def c1p(order_val):
        pos = {k: p for p, k in enumerate(np.argsort(order_val, kind='stable'))}
        ok = sum(1 for ks in sets if max(pos[k] for k in ks) - min(pos[k] for k in ks) == len(ks) - 1)
        return ok / len(sets) if sets else 0.0, pos
    best = max(((c1p(v), nm) for nm, v in cands.items()), key=lambda x: x[0][0])
    (q, pos), name = best
    print('候補の区間の割合:', {nm: round(c1p(v)[0], 3) for nm, v in cands.items()}, '選んだもの', name)
    vals = [0]
    return fam, stage, pos, q, vals


def spearman(a, b):
    ra = np.argsort(np.argsort(a)); rb = np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


if __name__ == '__main__':
    rows, sense, cols, isint, A = read_mps(sys.argv[1])
    fam, stage, pos, q, ev = detect(rows, sense, cols, isint, A)
    nint = sum(isint.values())
    cover = sum(1 for j in stage if isint[cols[j]])
    print(f'行 {len(rows)} 列 {len(cols)} 整数 {nint} | 族の行 {len(fam)} 整数列の被覆 {cover / max(nint, 1):.2f} 隣の割合 {q:.2f} 固有値 {np.round(ev, 3)}')
    print('族の行 (並び順):', [fam[k] for k in sorted(range(len(fam)), key=lambda k: pos[k])][:30])
    # 答え合わせ: 族の行の名前の最後の数字と並びの順位
    nums = [int(re.findall(r'\d+', r)[-1]) if re.findall(r'\d+', r) else -1 for r in fam]
    if len(fam) > 2:
        print('族の行の名前の最後の数字と並びの Spearman:', round(spearman(nums, [pos[k] for k in range(len(fam))]), 3))
