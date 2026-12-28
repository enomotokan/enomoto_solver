"""解く順を変えても、状態・値・ノード数・LP の反復数が同じかを見る (1T の既定)。

  PYTHONPATH=<版の python> python3 order.py 出力.jsonl 並列数 [p58|wide 始め 終わり]

1 問ずつ別のプロセスで解いた時 (single) と、1 つのプロセスで順に (fwd)・逆順に (rev) 続けて解いた時を比べる。
p58 では cut (1 問ごとに、別の重い問題を 1.5 秒の上限で切ってから解く) も比べる。
"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path('/home/user/enomoto_solver')
P58 = """markshare_4_0 flugpl gr4x6 gt2 p0201 fiber blend2 dcmulti beavma khb05250 qnet1 exp-1-500-5-5 neos-3083819-nubu
graph20-20-1rand nu25-pr12 misc07 drayage-25-23 neos17 rout mik-250-20-75-4 binkar10_1 10teams""".split()
KEYS = ('status', 'objective', 'best_bound', 'nodes', 'lp_iterations')


def one(core_solve, tl):
    r = core_solve(tl)
    return [repr(r.get(k)) for k in KEYS]


HEAVY = 'roll3000 eil33-2 pk1 mc11 swath1 qiu noswot neos-860300'.split()


def worker(kind, items, th, cut=False):
    sys.path.insert(0, str(R / 'scripts'))
    out = []
    if kind == 'p58':
        from enomoto_solver import benchmark_highs as bh
        for i, n in enumerate(items):
            if cut:
                bh._read_our_model(R / '.miplib_cache' / f'{HEAVY[i % len(HEAVY)]}.mps')[0].solve(None, False, 1.5, 1e-4, None, th)
            m = bh._read_our_model(R / '.miplib_cache' / f'{n}.mps')[0]
            out.append((n, one(lambda tl: m.solve(None, False, tl, 1e-4, None, th), float(os.environ.get('ORDER_TL', 60)))))
    else:
        import lp_fuzz_wide as W
        import enomoto_solver.model as M
        # Python の口は反復数を返さないので、間で受けて控える
        keep = {}
        real = M._core.Model if hasattr(M._core, 'Model') else M._core.PyModel
        class Spy:
            def __init__(s, *a, **k): s.__dict__['_m'] = real(*a, **k)
            def __getattr__(s, k): return getattr(s._m, k)
            def solve(s, *a, **k):
                r = s._m.solve(*a, **k); keep['r'] = r; return r
        class Core:
            def __getattr__(s, k): return Spy if getattr(real, '__name__', '') == k else getattr(real_core, k)
        real_core = M._core
        M._core = Core()
        for n in items:
            W.ours(W.gen(int(n), True))
            out.append((n, [repr(keep['r'].get(k)) for k in KEYS]))
    print('@@' + json.dumps(out))


if __name__ == '__main__':
    if sys.argv[1] == '--w':
        worker(sys.argv[2], sys.argv[4].split(','), int(sys.argv[3]), len(sys.argv) > 5); sys.exit()
    outp, par, kind = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    items = P58 if kind == 'p58' else [str(s) for s in range(int(sys.argv[4]), int(sys.argv[5]))]
    th = os.environ.get('ORD_THREADS', '1')
    jobs = [('fwd', items), ('rev', items[::-1])] + ([('cut', items)] if kind == 'p58' else []) + [('single', [n]) for n in items]
    def run(j):
        p = subprocess.run([sys.executable, __file__, '--w', kind, th, ','.join(j[1])] + (['cut'] if j[0] == 'cut' else []), capture_output=True, text=True)
        l = [x for x in p.stdout.splitlines() if x.startswith('@@')]
        return j[0], dict(json.loads(l[-1][2:])) if l else {'?': p.stderr[-300:]}
    res = {'single': {}, 'fwd': {}, 'rev': {}} | ({'cut': {}} if kind == 'p58' else {})
    with ThreadPoolExecutor(par) as ex:
        for k, d in ex.map(run, jobs):
            if '?' in d: print('失敗', k, d['?'])
            res[k].update(d)
    json.dump(res, open(outp, 'w'), indent=0, ensure_ascii=False)
    bad = [n for n in items if len({json.dumps(d.get(n)) for d in res.values()}) > 1]
    for n in bad: print('違い', n, *(f'{k} {d.get(n)}' for k, d in res.items()))
    print(kind, len(items), '問: 順で違う数', len(bad))
