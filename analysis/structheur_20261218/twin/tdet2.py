"""時間の添字の検出の試し 2 (閾値なし)。
1. 族の候補: (a) 長い行から順に列の重ならない行を拾う族、(b) 向き・長さが同じ行の組 (列が重ならない部分を長い順に拾う)。3 本以上のものだけ
2. 族の行 = 段。族に入らない列には、族の列と同じ行に出て、その行の段がただ 1 つのとき段を伝える (変わらなくなるまで)
3. 段どうしのつながり (族に入らない行が含む段の組の回数) を、Fiedler (ふつう・正規化)・次数の順で並べ、つなぎの行が区間になる割合の高いものを取る
4. 点数 = 段の付いた整数列の割合 × 区間の割合。最も高い族を取る
使い方: python3 -I tdet2.py 問題.mps.gz (名前の最後の数字との Spearman を答え合わせに出す)"""
import gzip, re, sys
from collections import defaultdict
import numpy as np

exec(open(__file__.replace('tdet2.py', 'tdet.py')).read().split('def detect')[0])


def spearman(a, b):
    ra = np.argsort(np.argsort(a)); rb = np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def seriate(n, sets):
    W = np.zeros((n, n))
    for ks in sets:
        for a in range(len(ks)):
            for b in range(a + 1, len(ks)):
                W[ks[a], ks[b]] += 1
                W[ks[b], ks[a]] += 1
    deg = W.sum(1)
    cands = {'degree': deg + 1e-9 * np.arange(n)}
    if n > 2 and deg.sum() > 0:
        try:
            cands['fiedler'] = np.linalg.eigh(np.diag(deg) - W)[1][:, 1]
            dm = 1 / np.sqrt(np.maximum(deg, 1e-12))
            cands['nfiedler'] = dm * np.linalg.eigh(np.eye(n) - dm[:, None] * W * dm[None, :])[1][:, 1]
        except Exception:
            pass

    from math import comb
    inf = [ks for ks in sets if len(ks) < n]
    # でたらめな並びで k 段の組が区間になる確率 (n-k+1)/C(n,k) の平均 (偶然の割合)
    qr = float(np.mean([(n - len(ks) + 1) / comb(n, len(ks)) for ks in inf])) if inf else 1.0

    def c1p(v):
        pos = np.empty(n, int)
        pos[np.argsort(v, kind='stable')] = np.arange(n)
        ok = sum(1 for ks in inf if pos[ks].max() - pos[ks].min() == len(ks) - 1)
        q = ok / len(inf) if inf else 0.0
        return (max(0.0, (q - qr) / (1 - qr)) if qr < 1 else 0.0), pos

    best = max(((c1p(v), nm) for nm, v in cands.items()), key=lambda x: x[0][0])
    return best[0][0], best[0][1], best[1]


def evaluate(fam, rows, rcols, isint_j, ncols):
    stage = -np.ones(ncols, int)
    for k, r in enumerate(fam):
        stage[rcols[r]] = k
    famset = set(fam)
    others = [r for r in rows if r not in famset]
    changed = True
    while changed:
        changed = False
        for r in others:
            js = rcols[r]
            ks = set(stage[js][stage[js] >= 0].tolist())
            if len(ks) == 1:
                k = ks.pop()
                un = js[stage[js] < 0]
                if len(un):
                    stage[un] = k
                    changed = True
    sets = []
    for r in others:
        ks = np.unique(stage[rcols[r]][stage[rcols[r]] >= 0])
        if len(ks) >= 2:
            sets.append(ks)
    q, pos, how = seriate(len(fam), sets)
    nint = isint_j.sum()
    cover = (isint_j & (stage >= 0)).sum() / max(nint, 1)
    return cover * q, cover, q, how, stage, pos


def detect(rows, sense, cols, isint, A):
    ci = {c: j for j, c in enumerate(cols)}
    rcols = {r: np.array([ci[c] for c in A[r]], int) for r in rows}
    isint_j = np.array([isint[c] for c in cols])
    withint = [r for r in rows if isint_j[rcols[r]].any() and len(rcols[r]) >= 2]

    def pack(cands):
        used = np.zeros(len(cols), bool)
        fam = []
        for r in sorted(cands, key=lambda r: -len(rcols[r])):
            if used[rcols[r]].any():
                continue
            fam.append(r)
            used[rcols[r]] = True
        return fam

    fams = {'greedy': pack(withint)}
    groups = defaultdict(list)
    for r in withint:
        groups[(sense[r], len(rcols[r]))].append(r)
    groups2 = defaultdict(list)
    for r in withint:
        groups2[(sense[r], 'log2', int(np.log2(len(rcols[r]))))].append(r)
    groups.update(groups2)
    for key, g in groups.items():
        if len(g) >= 3:
            f = pack(g)
            if len(f) >= 3:
                fams[f'group{key}'] = f
    res = []
    for nm, fam in fams.items():
        if len(fam) < 3:
            continue
        sc, cover, q, how, stage, pos = evaluate(fam, rows, rcols, isint_j, len(cols))
        res.append((sc, nm, cover, q, how, fam, stage, pos))
    res.sort(key=lambda x: -x[0])
    return res


if __name__ == '__main__':
    rows, sense, cols, isint, A = read_mps(sys.argv[1])
    res = detect(rows, sense, cols, isint, A)
    for sc, nm, cover, q, how, fam, stage, pos in res[:5]:
        nums = [int(re.findall(r'\d+', r)[-1]) if re.findall(r'\d+', r) else -1 for r in fam]
        sp = spearman(nums, pos) if len(fam) > 2 else float('nan')
        print(f'{nm:24s} 族 {len(fam):5d} 点数 {sc:.3f} 被覆 {cover:.2f} 区間 {q:.3f} ({how}) 族の行の名前の最後の数字との Spearman {sp:.3f} 例 {fam[:2]}')
