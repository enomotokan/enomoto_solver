"""時計が道筋を決めている箇所を探す: clocksites.py 共有ライブラリのある python 種(カンマ区切り) [乱数の種の数] [p58]
全箇所を決まった時計にした走り (基準) と、箇所の組だけに乱数の遅れを足した走りを比べ、違えば最小の組まで縮める。その組を除いて、違わなくなるまで続ける。箇所は関数の名前 (と行) つきで出す。"""
import os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__)); py, seeds = sys.argv[1], sys.argv[2]
ns = int(sys.argv[3]) if len(sys.argv) > 3 else 4; p58 = 'p58' in sys.argv[4:]
tmp = tempfile.mkdtemp(); so = f'{py}/enomoto_solver/_core.abi3.so'
subprocess.run(['gcc', '-O2', '-shared', '-fPIC', '-o', f'{tmp}/v.so', f'{here}/vclock.c', '-ldl'], check=True)
open(f'{tmp}/std', 'w').write(subprocess.run(['bash', f'{here}/stdrng.sh', so], capture_output=True, text=True).stdout)
cnt = 0
def run(sites, seed, item, log=None):
    global cnt; cnt += 1
    e = dict(os.environ, LD_PRELOAD=f'{tmp}/v.so', VC_STD=f'{tmp}/std', VC_SEED=str(seed), PYTHONPATH=py, OPENBLAS_NUM_THREADS='1')
    if sites is not None:
        f = tempfile.NamedTemporaryFile('w', dir=tmp, delete=False); f.write('\n'.join(sites)); f.close(); e['VC_SITES'] = f.name
    if log: e['VC_LOG'] = log
    c = [sys.executable, f'{here}/../order.py', '--w', 'p58' if p58 else 'wide', '1', item]
    try: r = subprocess.run(c, env=e, capture_output=True, text=True, timeout=300).stdout
    except subprocess.TimeoutExpired: return '時間切れ'
    return [l for l in r.splitlines() if l.startswith('@@')]
ex = ThreadPoolExecutor(4)
items = seeds.split(',')
S = set()
base = {}
for it in items:
    a = run(None, 0, it, f'{tmp}/log'); S |= {l.split()[0] for l in open(f'{tmp}/log')}
    base[it] = a; print(it, '基準', a, '再現', a == run(None, 0, it), flush=True)
    for s, r in enumerate(ex.map(lambda s: run(None, s, it, f'{tmp}/log{s}'), range(1, ns + 1)), 1):
        S |= {l.split()[0] for l in open(f'{tmp}/log{s}')}
        print('  全箇所に遅れ', s, '同じ' if r == a else r, flush=True)
S = sorted(S, key=lambda v: int(v, 16)); print('箇所', len(S), flush=True)
def dirty(g): return any(ex.map(lambda t: run(g, t[0], t[1]) != base[t[1]], [(s, it) for it in items for s in range(1, ns + 1)]))
bad = []
def ddmin(g):
    """道筋を変える最小の組 (どれを抜いても変わらなくなる)"""
    n = 2
    while len(g) > 1:
        k = max(1, len(g) // n); P = [g[i:i + k] for i in range(0, len(g), k)]
        for q in P:
            if dirty(q): g, n = q, 2; break
        else:
            for q in P if len(P) > 2 else []:
                r = [v for v in g if v not in set(q)]
                if dirty(r): g, n = r, max(n - 1, 2); break
            else:
                if k == 1: break
                n = min(len(g), 2 * n)
    return g
while dirty(S):
    b = ddmin(S); bad += b; print('組', b, flush=True); S = [v for v in S if v not in set(b)]
syms = []
for l in subprocess.run(['nm', '-C', '--defined-only', '-S', so], capture_output=True, text=True).stdout.splitlines():
    m = re.match(r'([0-9a-f]+) ([0-9a-f]+) [tTwW] (.*)', l)
    if m: syms.append((int(m[1], 16), int(m[2], 16), m[3]))
for b in bad:
    v = int(b, 16); print(b, *(f'{n}+{v-a:x}' for a, z, n in syms if a <= v < a + z))
if bad:  # 行番号つきのビルド (CARGO_PROFILE_RELEASE_DEBUG=line-tables-only) なら行を出す。戻り番地なので 1 引く
    r = subprocess.run(['addr2line', '-i', '-e', so] + [hex(int(b, 16) - 1) for b in bad], capture_output=True, text=True).stdout
    print('\n'.join(l for l in r.splitlines() if '/src/' in l and '/rustc/' not in l and 'library/' not in l))
print('走りの数', cnt)
