"""SUMCUT の比べ (FMjE の分): python run.py パッケージの置き場 元の MPS (.mps.gz) の置き場 問題:種:秒:始めの腕の番 ...

腕は def (札なし) / p / o (ENOMOTO_MIP_SUMCUT=p / =o)。1 問 1 種の 3 腕を続けて回し、始めの腕を問題・種ごとにずらす。1T・直列。
1 走は bounds.py --one (WIDECOEF の形)。結果は同じ置き場の res.jsonl に 1 走 1 行 (済んだ走は飛ばす)、ログは logs/ (git には入れない)。
途中の時点 (300・600 秒、上限より前だけ) の下界・解は、木の経過の行「MIP: <秒>s nodes … lb … ub …」のうち、その秒までの最後の行から取る
(この値は内側の問題の向き・値で、畳んだ木 (MIP_FOLD) では持ち上げる前の値になることがある)。
first_inc・last_inc は「MIP: new incumbent <値> … (<秒>s)」の最初と最後 (秒, 値)。

解き直し (「MIP: restart <k> (…) (<秒>s)」) のたびにログの時計は 0 から数え直すので、それまでの解き直しの秒を足して
走りの始めからの秒にする (sct2 の種 3 で見つかった読み違いの直し)。解き直しの後の incumbent の値は、解き直しの presolve の
定数を抜いた内側の値になることがある (sct2 では -230.99 が 262.34 と出る)。そこで、最後の incumbent の値が結果の objective と
合わないときは、最初の解き直しより前の incumbent だけを値として信じ (inc_shift=True)、
- last_inc: objective が解き直しの前の最良と同じならその (秒, 値)、違えば (最後の incumbent の秒, objective)
- ub<t>: 信じられる incumbent と、解き直しの前の木の行の ub のうち、その秒までの最良
とする。lb<t> はその秒までの木の行の lb の最良 (解き直しの直後は根から数え直して下がることがあるため)。"""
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
RST = re.compile(r'^MIP: restart \d+ \(.*\(([0-9.]+)s\)$')


def fnum(s):
    try:
        return float(s)
    except ValueError:
        return None


def parse(lines, r, tl):
    """木の行・incumbent の行を、解き直しをまたいだ走りの始めからの秒に直して読む。"""
    off, seg = 0.0, 0
    tree, inc = [], []
    for l in lines:
        m = TREE.match(l)
        if m:
            tree.append((off + float(m[1]), int(m[2]), fnum(m[3]), fnum(m[4]), seg))
            continue
        m = INC.match(l)
        if m:
            inc.append((off + float(m[2]), fnum(m[1]), seg))
            continue
        m = RST.match(l)
        if m:
            off += float(m[1])
            seg += 1
    mx = r.get('sense') == 'maximize'
    better = max if mx else min
    obj = r.get('objective')
    close = lambda a, b: a is not None and b is not None and abs(a - b) <= 1e-6 * max(1.0, abs(b))
    shift = bool(inc) and obj is not None and not close(inc[-1][1], obj)
    good = [x for x in inc if not shift or x[2] == 0]
    out = dict(inc_shift=shift, restarts=seg)
    for t in (300, 600):
        if t < tl:
            last = [x for x in tree if x[0] <= t]
            lbs = [x[2] for x in last if x[2] is not None and abs(x[2]) != float('inf')]
            out[f'lb{t}'] = (min if mx else max)(lbs) if lbs else None
            ubs = [x[1] for x in good if x[0] <= t] + [x[3] for x in last if (not shift or x[4] == 0) and x[3] is not None and abs(x[3]) != float('inf')]
            out[f'ub{t}'] = better(ubs) if ubs else None
            out[f'nodes{t}'] = last[-1][1] if last else None
    out['first_inc'] = [inc[0][0], inc[0][1]] if inc else None
    if not inc:
        out['last_inc'] = None
    elif not shift:
        out['last_inc'] = [inc[-1][0], inc[-1][1]]
    else:
        g0 = [x for x in inc if x[2] == 0]
        b0 = better(g0, key=lambda x: x[1]) if g0 else None
        out['last_inc'] = [b0[0], b0[1]] if b0 and close(b0[1], obj) else [inc[-1][0], obj]
    return out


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
    row = dict(n=n, arm=arm, seed=seed, th=1, tl=float(tl), **r)
    row.update(parse(lines, r, tl))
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
