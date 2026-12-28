"""python3 count58.py <スレッド> <同時> <秒>: P58 の ×1・q1・q2 (種 1) を PURGE の入 (版 pp2) で回し、ログから掃いた回数を取る (秒は比べない)。続きから回る"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor as E
P = '/home/user/es_v/pp2'; C = '/home/user/enomoto_solver/.miplib_cache/'; out = 'count58.jsonl'
T, J, TL = sys.argv[1:4]
def one(p):
    e = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=P + '/python', OPENBLAS_NUM_THREADS='1', ENOMOTO_T_MIP_SEED='1', ENOMOTO_MIP_THREADS=T, ENOMOTO_MIP_LOG='1', ENOMOTO_MIP_PROOFIDX_PURGE='1')
    try: q = subprocess.run([sys.executable, P + '/scripts/run_miplib_benchmark.py', '--worker-ours', C + p + '.mps', '--time-limit', TL, '--threads', T], env=e, capture_output=True, text=True, cwd='/', timeout=400)
    except subprocess.TimeoutExpired: return dict(p=p, T=T, status='kill')
    r = [json.loads(l) for l in q.stdout.splitlines() if l.startswith('{')]; r = r[-1] if r else {}
    L = [(int(a), int(b)) for a, b in re.findall(r'PROOFIDX_PURGE: (\d+) -> (\d+)', q.stderr)]
    return dict(p=p, T=T, status=r.get('status'), obj=r.get('objective'), nodes=r.get('nodes'), time=r.get('time'), purge=len(L), before=max((a for a, _ in L), default=0))
ps = list(dict.fromkeys(x[0] for x in json.load(open('/home/user/enomoto_solver/analysis/infeas_20261224/jobs_p58_t1_s1.json'))))
done = {(r['p'], r['T']) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
with E(int(J)) as ex, open(out, 'a') as g:
    for r in ex.map(one, [p + q for p in ps for q in ('', '__q1', '__q2') if (p + q, T) not in done]): g.write(json.dumps(r) + '\n'); g.flush()
