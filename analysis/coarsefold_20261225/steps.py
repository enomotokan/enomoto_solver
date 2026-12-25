"""粗く畳んでから、必要な組だけ細かくする (診断。既定の道筋は変えない)。

python steps.py 出力.jsonl 書き出しの置き場 規則 段の数 1 段で分ける組の数 (1 未満なら、分けられる組のうちのその割合) 秒 MPS [名前]
  段 0 は DRCR の畳み (丸めなしの色の細分化、coarse.py の粗さ 0 と同じ)。段ごとに、選んだ組を 2 つに分けてから細分化し直し
  (等しい分け方を保つ)、和だけ整数の子を本体のソルバー (1T・直列) で「秒」だけ解く。分けるほど緩和は強くなる。
  規則 (分ける組の選び方):
    a  子の解 y を組の中で整数に配り (切り下げ・切り上げを順に)、元の行で破れる量が大きい組。分け方は、切り上げを受けた列と残り。
    b  y_Q が組の大きさで割り切れない (均等に配れない) 組を、大きさの順に。分け方は a と同じ。
    c  組の大きさ × |目的の係数| × (y_Q + 1) の大きい順。分け方は列の番号の前半と後半。
python steps.py --one MPS 秒 解の置き場.json   (子を 1 回解き、状態・下界・解を書く)
"""
import json, os, subprocess, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) > 1 and sys.argv[1] == '--one':
    sys.path.append(HERE + '/../../scripts')
    from pathlib import Path
    import run_miplib_benchmark as b
    from enomoto_solver import benchmark_highs as bh
    m = b._read_our_model_compat(bh, Path(sys.argv[2]))[0]
    t = time.perf_counter(); r = m.solve(None, False, float(sys.argv[3]), None, None, 1); t = time.perf_counter() - t
    g = lambda k: r.get(k) if hasattr(r, 'get') else getattr(r, k, None)
    x = g('x')
    json.dump(dict(status=g('status'), time=t, objective=g('objective'), best_bound=g('best_bound'), root_bound=g('root_bound'),
                   nodes=g('nodes'), x=None if x is None else [float(v) for v in x]), open(sys.argv[4], 'w'))
    sys.exit()

sys.path.insert(0, HERE)
import coarse as C
import highspy
INF = highspy.kHighsInf


def solve(path, tl, tmp):
    env = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS='1')
    try:
        subprocess.run([sys.executable, os.path.abspath(__file__), '--one', path, str(tl), tmp], env=env, capture_output=True, text=True, timeout=tl + 600, cwd='/')
        return json.load(open(tmp))
    except Exception as e:
        return dict(status='crash', err=str(e)[:200])


def distribute(P, Cc, y):
    """y を組の中で整数に配る (連続の組は均等に)。返すのは (元の x, 切り上げを受けた列の印)。"""
    cc = Cc['cc']; sg, d = Cc['sg'], Cc['d']
    xp = np.zeros(P['n']); up_mark = np.zeros(P['n'], bool)
    order = np.argsort(cc, kind='stable'); bnd = np.searchsorted(cc[order], np.arange(Cc['Q'] + 1))
    for q in range(Cc['Q']):
        mem = order[bnd[q]:bnd[q + 1]]; k = len(mem); v = y[q]
        if Cc['isint'][q]:
            v = round(v); base = np.floor(v / k); rem = int(round(v - base * k))
            xp[mem] = base; xp[mem[:rem]] += 1; up_mark[mem[:rem]] = True
        else:
            xp[mem] = v / k
    return d + sg * xp, up_mark


def scores(P, Cc, y, rule):
    cc = Cc['cc']; Q = Cc['Q']; size = np.bincount(cc, minlength=Q)
    x, upm = distribute(P, Cc, y)
    if rule == 'c':
        s = size * np.abs(Cc['c']) * (np.abs(y) + 1)
        return np.where(size > 1, s, -1), None
    if rule == 'b':
        frac = np.array([Cc['isint'][q] and abs(round(y[q]) / size[q] - round(round(y[q]) / size[q])) > 1e-9 for q in range(Q)])
        return np.where((size > 1) & frac, size.astype(float), -1), upm
    # a: 元の行で破れる量を、破れた行に係数を持つ組へ配る
    act = np.zeros(P['m']); np.add.at(act, P['row'], P['val'] * x[P['col']])
    viol = np.maximum(P['rlo'] - act, 0) + np.maximum(act - P['rup'], 0)
    viol = np.where(np.isfinite(viol), viol, 0)
    w = viol[P['row']] * np.abs(P['val'])
    s = np.zeros(Q); np.add.at(s, cc[P['col']], w)
    # 均等に配れる組 (切り上げを受けた列がない) は分けても割れ方が変わらない
    mixed = np.zeros(Q, bool); np.logical_or.at(mixed, cc, upm); allup = np.ones(Q, bool); np.logical_and.at(allup, cc, upm)
    return np.where((size > 1) & mixed & ~allup & (s > 0), s, -1), upm


def split(cc, Q, picks, upm):
    cc = cc.copy(); nxt = Q
    for q in picks:
        mem = np.nonzero(cc == q)[0]
        if upm is not None:
            part = mem[upm[mem]]
            if 0 < len(part) < len(mem): cc[part] = nxt; nxt += 1; continue
        cc[mem[len(mem) // 2:]] = nxt; nxt += 1
    return cc


if __name__ == '__main__':
    out, dd, rule, K, per, tl, f = sys.argv[1:8]; K, per, tl = int(K), float(per), float(tl)
    name = sys.argv[8] if len(sys.argv) > 8 else os.path.basename(f).split('.mps')[0]
    os.makedirs(dd, exist_ok=True)
    P = C.load(f); cc = None; tmp = f'{dd}/{name}.{rule}.sol.json'
    for k in range(K + 1):
        t = time.perf_counter(); Cc = C.coarse(P, 0.0, cc0=cc); tf = time.perf_counter() - t
        g = f'{dd}/{name}.{rule}.s{k}.mps'; C.build(Cc, True).writeModel(g)
        r = solve(g, tl, tmp)
        y = np.array(r['x']) if r.get('x') is not None else None
        rec = dict(name=name, rule=rule, step=k, n=P['n'], m=P['m'], Q=int(Cc['Q']), rows=int(Cc['rows']), nint=int(Cc['isint'].sum()), fold_t=round(tf, 2),
                   **{kk: r.get(kk) for kk in ('status', 'time', 'objective', 'best_bound', 'root_bound', 'nodes', 'err')})
        if y is None and rule == 'c': y = np.zeros(Cc['Q'])
        if k < K and y is not None and len(y) == Cc['Q']:
            s, upm = scores(P, Cc, y, rule); k_ = int(per) if per >= 1 else max(1, int(per * int((s > 0).sum())))
            picks = [q for q in np.argsort(-s)[:k_] if s[q] > 0]
            rec['picks'] = len(picks)
        else:
            picks = []
        with open(out, 'a') as h: h.write(json.dumps(rec) + '\n')
        print(json.dumps(rec), flush=True)
        if not picks or Cc['Q'] >= P['n']: break
        cc = split(Cc['cc'], Cc['Q'], picks, upm)
