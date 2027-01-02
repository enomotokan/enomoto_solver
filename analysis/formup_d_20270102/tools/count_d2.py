"""手 d の数え直し (誤差なしの dupsw.merge、HiGHS の前処理を最後まで)。python3 count_d2.py <list> → ../count_d2.jsonl"""
import sys, json, subprocess, os, glob
D = '/home/user/enomoto_solver/.miplib_cache'; out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'count_d2.jsonl')
if sys.argv[1] == 'one':
    import time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from lib import *; import dupsw; dupsw.VERB = False
    p = sys.argv[2]; f = sorted(glob.glob(f'{D}/{p}.mps*'))[0]; t = time.time(); m = hpre(read(f)); t1 = time.time(); q, sub = dupsw.merge(m)
    print(json.dumps(dict(p=p, rows=int(m['A'].shape[0]), cols=int(m['A'].shape[1]), merged=len(sub), rows_dropped=int(m['A'].shape[0] - q['A'].shape[0]), pre_sec=round(t1 - t, 1), d_sec=round(time.time() - t1, 2)))); sys.exit()
done = {json.loads(l)['p'] for l in open(out)} if os.path.exists(out) else set()
for p in [l.strip() for l in open(sys.argv[1]) if l.strip()]:
    if p in done: continue
    try:
        r = subprocess.run([sys.executable, __file__, 'one', p], capture_output=True, text=True, timeout=400)
        line = r.stdout.strip().splitlines()[-1] if r.returncode == 0 and r.stdout.strip() else json.dumps(dict(p=p, err=(r.stderr or '')[-200:] or f'rc={r.returncode}'))
    except subprocess.TimeoutExpired: line = json.dumps(dict(p=p, err='timeout'))
    open(out, 'a').write(line + '\n')
