"""「前処理で元の問題で実行可能と確かめた解があるのに、終わりの答えに解がない」走を数える (HEAD5 の依頼、2026-12-27):
python3 lostsol.py ログの置き場... 。run_s6.py のログ (<札>_<問題>_s<種>.log.gz) と、analysis/*/res*.jsonl の同じ札・問題・種の結果を突き合わせる。
ログの目印: `PRECHAIN L: the best solution found in the presolve (<値> where found) is feasible in the original problem`"""
import glob, gzip, json, re, sys
from pathlib import Path
R = Path('/home/user/enomoto_solver/analysis')
res = {}
for f in R.glob('*/res*.jsonl'):
    for l in open(f, errors='replace'):
        try:
            r = json.loads(l)
        except Exception:
            continue
        if isinstance(r, dict) and 'tag' in r and 'problem' in r and 'seed' in r:
            res[(r['tag'], r['problem'], r['seed'])] = (f.name, r.get('result') or {})
pat = re.compile(r'PRECHAIN L: the best solution found in the presolve \(([-0-9.e+]+) where found\) is feasible in the original problem')
n = hit = 0
for d in sys.argv[1:]:
    for lf in sorted(Path(d).glob('*.log.gz')):
        m = re.match(r'(.+?)_(.+)_s(\d+)\.log\.gz$', lf.name)
        if not m:
            continue
        n += 1
        try:
            t = gzip.open(lf, 'rt', errors='replace').read()
        except Exception:
            continue
        v = pat.findall(t)
        if not v:
            continue
        # 札に _ を含むことがあるので、結果の表で合う切り方を探す
        parts = lf.name[:-len('.log.gz')].rsplit('_s', 1); stem, seed = parts[0], int(parts[1])
        key = next(((stem[:i], stem[i + 1:], seed) for i in range(len(stem)) if stem[i] == '_' and (stem[:i], stem[i + 1:], seed) in res), None)
        if key is None:
            continue
        fn, r = res[key]
        if r.get('objective') is None:
            hit += 1
            print(json.dumps({'log': lf.name, 'res': fn, 'status': r.get('status'), 'presolve_feasible': v[-1]}), flush=True)
print(json.dumps({'kind': 'summary', 'logs': n, 'lost': hit}))
