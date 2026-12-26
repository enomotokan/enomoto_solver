"""根の終わりの下界 L と解の値 U を目的の範囲として渡して前処理をやり直すと、どれだけ余分に縮むかの数え (解かない)。

python objrange.py パッケージ MPS の置き場 作業の置き場 出力.jsonl [並列] [問題 ...]
  L・U は analysis/ の記録 (sidebyside_20261224 など、既定の設定) の root_bound と、60 秒までの最良の解の値 (なければ終わりの解)。
  base 何も足さない / U 上限だけ / L 下限だけ / LU 両方。目的が 1 列ならその列の境界、2 列以上なら行 L <= c x <= U を足す。どちらも 1e-6 (相対) 緩める。
  値は本番の前処理の後の根の LP の (行, 固定でない列, 非零)。初めの版は畳み込みの判定用の簡易版 (presolve_for_fold) の数で、誤りだった。
  足した目的の行も数に入る (U・L・LU で共通)。
"""
import glob, json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np, highspy
R = os.path.dirname(os.path.abspath(__file__)); pkg, M, W, out = sys.argv[1:5]; J = int(sys.argv[5]) if len(sys.argv) > 5 else 1; only = sys.argv[6:]


def records():
    v = {}
    for d in ('sidebyside_20261224', 'rel240f_20261223', 'rel240e_20261218'):
        for f in sorted(glob.glob(f'{R}/../{d}/res_*.jsonl')):
            for l in open(f):
                r = json.loads(l); q = r.get('result')
                if isinstance(q, dict) and q.get('root_bound') is not None and q.get('objective') is not None:
                    v.setdefault(r['problem'], []).append(((d != 'sidebyside_20261224', r.get('cfg') != 'def_t1'), q))
    o = {}
    for n, a in v.items():
        q = min(a, key=lambda t: t[0])[1]; L, F = q['root_bound'], q['objective']
        t = [x[1] for x in q.get('trace') or [] if x[0] <= 60]; U = t[-1] if t else F
        if abs(F - L) > 1e-6 * max(1, abs(F)) and abs(L) < 1e19: o[n] = (L, U, F)
    return o


def read(f):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.readModel(f); return h


def pre(f, tag):
    """本番の道で解き始め、最初の `root LP size` の行 (前処理・対称性の行の後) が出たら止める"""
    e = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(OPENBLAS_NUM_THREADS='1', PYTHONPATH=pkg, ENOMOTO_MIP_THREADS='1', ENOMOTO_MIP_LOG='1'); t = time.time(); coef = 0; j = None; P = None
    q = subprocess.Popen([sys.executable, '-B', R + '/bounds.py', '--one', f, '300', '0'], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', cwd='/')
    for l in q.stdout:
        if P is None and (m := re.search(r'presolve: tightened (\d+) coefficients', l)): coef += int(m[1])
        if m := re.search(r'MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)', l):
            P = [int(x) for x in m.groups()]; q.kill(); break
        if l.startswith('{"sense"'): j = json.loads(l)
    q.wait(); s = round(time.time() - t, 1)
    return dict(p=P, coef=coef, s=s) if P else dict(st=j['status'] if j else 'none', s=s)


def one(n, L, U, F):
    with tempfile.TemporaryDirectory(dir=W) as T:
        h = read(f'{M}/{n}.mps.gz'); lp = h.getLp(); c = np.array(lp.col_cost_); J = np.nonzero(c)[0]; mx = lp.sense_ == highspy.ObjSense.kMaximize; off = lp.offset_
        r = dict(n=n, L=L, U=U, F=F, nobj=len(J), rows=h.getNumRow(), cols=h.getNumCol(), nz=h.getNumNz()); del h
        eL, eU = 1e-6 * max(1, abs(L)), 1e-6 * max(1, abs(U)); inf = highspy.kHighsInf
        for a in ('base', 'U', 'L', 'LU'):
            h = read(f'{M}/{n}.mps.gz'); lo, up = -inf, inf
            if 'U' in a: lo, up = (U - eU - off, inf) if mx else (-inf, U + eU - off)
            if 'L' in a: lo, up = (lo, L + eL - off) if mx else (L - eL - off, up)
            if a != 'base':
                if len(J) == 1:
                    j = int(J[0]); k = c[j]; x, y = lo / k if abs(lo) < inf else -inf * np.sign(k), up / k if abs(up) < inf else inf * np.sign(k); x, y = min(x, y), max(x, y)
                    x, y = max(x, lp.col_lower_[j]), min(y, lp.col_upper_[j])
                    if lp.integrality_ and lp.integrality_[j] == highspy.HighsVarType.kInteger: x, y = np.ceil(x - 1e-6), np.floor(y + 1e-6)
                    h.changeColBounds(j, float(x), float(y))
                else: h.addRow(float(lo), float(up), len(J), J.astype(np.int32), c[J])
            h.writeModel(f'{T}/{a}.mps'); del h; r[a] = pre(f'{T}/{a}.mps', f'{T}/{a}x')
            for f in glob.glob(f'{T}/{a}*'): os.remove(f)
    return r


if __name__ == '__main__':
    rec = records(); done = {json.loads(l)['n'] for l in open(out)} if os.path.exists(out) else set()
    todo = sorted((n for n in (only or rec) if n in rec and n not in done and os.path.exists(f'{M}/{n}.mps.gz')), key=lambda n: os.path.getsize(f'{M}/{n}.mps.gz'))
    print(len(rec), 'todo', len(todo), 'no mps', sorted(set(rec) - done - set(todo))[:300], flush=True)
    def go(n):
        try: r = one(n, *rec[n])
        except Exception as e: r = dict(n=n, error=repr(e)[:300])
        with open(out, 'a') as f: f.write(json.dumps(r) + '\n')
    with ThreadPoolExecutor(J) as ex: list(ex.map(go, todo))
