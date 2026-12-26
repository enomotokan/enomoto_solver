"""SUMCUT の比べ (FMjE の分): python run.py パッケージの置き場 元の MPS (.mps.gz) の置き場 問題:種:秒:始めの腕の番 ...

腕は def (札なし) / p / o (ENOMOTO_MIP_SUMCUT=p / =o)。1 問 1 種の 3 腕を続けて回し、始めの腕を問題・種ごとにずらす。1T・直列。
1 走は bounds.py --one (WIDECOEF の形)。結果は同じ置き場の res.jsonl に 1 走 1 行 (済んだ走は飛ばす)、ログは logs/ (git には入れない)。
途中の時点 (300・600 秒、上限より前だけ) の下界・解は、木の経過の行「MIP: <秒>s nodes … lb … ub …」のうち、その秒までの最後の行から取る
(この値は内側の問題の向き・値で、畳んだ木 (MIP_FOLD) では持ち上げる前の値になることがある)。
first_inc・last_inc は「MIP: new incumbent <値> … (<秒>s)」の最初と最後 (秒, 値)。"""
import gzip, json, os, re, subprocess, sys
from pathlib import Path

D = Path(__file__).resolve().parent
B = D.parent / 'bounds.py'
OUT = D / 'res.jsonl'
LOGS = D / 'logs'
LOGS.mkdir(exist_ok=True)
ARMS = [('def', None), ('p', 'p'), ('o', 'o')]
TREE = re.compile(r'^MIP: +([0-9.]+)s nodes +(\d+) .* lb (\S+) ub (\S+)')
INC = re.compile(r'^MIP: new incumbent (\S+) .*\(([0-9.]+)s\)')


def fnum(s):
    try:
        return float(s)
    except ValueError:
        return None


def one(pkg, mb, n, seed, tl, arm, v):
    done = {(r['n'], r['arm'], r['seed'], r['tl']) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
    if (n, arm, seed, float(tl)) in done:
        return
    env = {k: x for k, x in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(PYTHONPATH=pkg, OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS='1', ENOMOTO_MIP_LOG='1', ENOMOTO_T_MIP_SEED=str(seed))
    if v:
        env['ENOMOTO_MIP_SUMCUT'] = v
    p = subprocess.run([sys.executable, str(B), '--one', f'{mb}/{n}.mps.gz', str(tl), '0'], env=env, cwd='/', capture_output=True, text=True)
    log = p.stdout + p.stderr
    with gzip.open(LOGS / f'{arm}_{n}_s{seed}_t{tl}.log.gz', 'wt') as f:
        f.write(log)
    lines = log.splitlines()
    res = [l for l in lines if l.startswith('{"sense"')]
    r = json.loads(res[-1]) if res else dict(status='crash', rc=p.returncode)
    tree = [(float(m[1]), int(m[2]), fnum(m[3]), fnum(m[4])) for m in map(TREE.match, lines) if m]
    inc = [(float(m[2]), fnum(m[1])) for m in map(INC.match, lines) if m]
    row = dict(n=n, arm=arm, seed=seed, th=1, tl=float(tl), **r)
    for t in (300, 600):
        if t < tl:
            last = [x for x in tree if x[0] <= t]
            row[f'lb{t}'] = last[-1][2] if last else None
            row[f'ub{t}'] = last[-1][3] if last else None
            row[f'nodes{t}'] = last[-1][1] if last else None
    row['first_inc'] = list(inc[0]) if inc else None
    row['last_inc'] = list(inc[-1]) if inc else None
    row['sumcut'] = [l for l in lines if 'MIP: SUMCUT' in l]
    row['restart'] = [l for l in lines if 'restart check' in l or 'restart 1' in l]
    row['panicked'] = any('panicked' in l for l in lines)
    with open(OUT, 'a') as f:
        f.write(json.dumps(row) + '\n')
    print(n, arm, seed, tl, r.get('status'), r.get('objective'), r.get('best_bound'), r.get('nodes'), flush=True)


if __name__ == '__main__':
    pkg, mb = sys.argv[1:3]
    for job in sys.argv[3:]:
        n, seed, tl, k = job.split(':')
        k = int(k) % 3
        for arm, v in ARMS[k:] + ARMS[:k]:
            one(pkg, mb, n, int(seed), int(tl), arm, v)
