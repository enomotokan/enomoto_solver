"""前処理の中の VB01 の数え: python3 vbcount.py 版のパス スレッド数 並列 出力.jsonl
P58 と 240 問を制限 300 秒で解き始め、根の LP の始まり (前処理の終わり) か 240 秒で止めて、VB01 の回ごとの行を読む (続きから)"""
import glob, json, os, re, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
pkg, th, par, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
S = '/tmp/claude-0/s/791432708103/scratchpad/'; B = '/home/user/enomoto_solver/analysis/sumfold_20261225/bounds.py'
seen = {}
for d in [S + x for x in ('mb', 'coll', 'un', 'hit', 'hv', 'c240', 'pm')] + ['/home/user/enomoto_solver/.miplib_cache']:
    for f in glob.glob(d + '/*.mps*'): seen.setdefault(os.path.basename(f).split('.mps')[0], f)
p58 = [x.strip() for x in open(S + 'p58.lst') if x.strip()]; c240 = open(S + 'c240/names').read().split()
names = sorted(set(p58) | set(c240)); print('一覧', len(names), 'ない', [n for n in names if n not in seen], flush=True)
done = {json.loads(l)['name'] for l in open(out)} if os.path.exists(out) else set()
lock = threading.Lock()
if len(sys.argv) > 5: names = [n for n in names if n in set(open(sys.argv[5]).read().split())]
def one(n):
    env = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(OPENBLAS_NUM_THREADS='1', PYTHONPATH=pkg, ENOMOTO_MIP_LOG='1', ENOMOTO_T_MIP_SEED='1', ENOMOTO_MIP_THREADS=th)
    t0 = time.time(); p = subprocess.Popen([sys.executable, B, '--one', seen[n], '300', '0'], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', cwd='/', start_new_session=True)
    tm = threading.Timer(240, lambda: os.killpg(p.pid, signal.SIGKILL)); tm.start()
    r = dict(name=n, p58=n in p58, c240=n in c240, th=int(th), runs=[], start=None, end='end', comp=0); cur = None
    new = lambda: dict(fix=[], sub=[], z=None, secs=None, fixed=0, changed=0, opt=False, used=True, comp=r['comp'])
    for l in p.stdout:
        if 'MIP: COMPSPLIT' in l: r['comp'] = 1
        if m := re.search(r'MIP:   (VB01 \([^)]*\)): sub-MIP stopped by the limit: (\w+), (\w+), (\d+) nodes, (\S+) ticks \(([\d.]+)s\)', l):
            cur = cur or new(); cur['sub'].append([m[1], m[2], m[3], int(m[4]), float(m[5]), float(m[6])])
        elif m := re.search(r'MIP:   (VB01 \([^)]*\)): sub-MIP solution (\S+)', l): cur['sub'][-1].append(float(m[2]))
        elif m := re.search(r'MIP:   (VB01 \([^)]*\)): (\d+) fixings, (\d+) backtracks(, infeasible)?, fixing rate (\S+)', l):
            cur = cur or new(); cur['fix'].append([m[1], int(m[2]), int(m[3]), bool(m[4]), float(m[5])])
        elif m := re.search(r'VB01 on the presolved problem: (\S+) \(([\d.]+)s\)', l):
            cur = cur or new(); cur['z'] = None if m[1] == 'none' else float(m[1]); cur['secs'] = float(m[2]); r['runs'].append(cur); cur = None
        elif re.search(r'VB01: \d+ bound nodes', l): r['runs'].append(dict(new(), used=False))
        elif (m := re.search(r'VBCLQ e: before the LP probing, bound .*?, (\d+) fixed in .*?, (\d+) columns changed', l)) and r['runs']: r['runs'][-1].update(fixed=int(m[1]), changed=int(m[2]))
        elif 'reaches the pseudo-objective bound' in l and r['runs']: r['runs'][-1]['opt'] = True
        elif m := re.search(r'SHRINK presolve end: restart 0, t \S+, incumbent (\S+?),', l): r['start'] = None if m[1] == 'none' else float(m[1])
        elif l.startswith('MIP: solving the root LP') or 'VB01 before the root LP' in l: r['end'] = 'rootlp'; break
    tm.cancel(); r['secs'] = round(time.time() - t0, 2)
    try: os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError: pass
    p.wait()
    if r['end'] == 'end' and r['secs'] > 239: r['end'] = 'cut240'
    with lock, open(out, 'a') as f: f.write(json.dumps(r) + '\n')
with ThreadPoolExecutor(par) as ex: list(ex.map(one, [n for n in names if n in seen and n not in done]))
