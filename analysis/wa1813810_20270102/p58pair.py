"""札の前後の P58 (1T)。PYTHONPATH=版 python3 p58pair.py path|sec 入力の置き場 出力.jsonl [秒の上限] [並べる数]
path: 道筋の比べ。並べて回し (秒は使わない)、節の上限 (ENOMOTO_MIP_NODE_LIMIT) 付きで節・LP の反復・目的値・下界を比べる。
sec: 秒の比べ。1 本ずつ、先に回す側を交互に替える。どちらの形も両腕とも ENOMOTO_MIP_REORDER=0 (並べ替えた入力をそのまま解く)。
切 = ENOMOTO_MIP_PRUNECHK_OFF=0、入 = 札なし。続きから回れる"""
import json, math, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
R = '/home/user/enomoto_solver'; mode, D, out = sys.argv[1:4]; TL = float(sys.argv[4]) if len(sys.argv) > 4 else 300; J = int(sys.argv[5]) if len(sys.argv) > 5 else 1
NL = os.environ.get('P58_NODES', '300'); P = os.environ.get('P58_LIST', '').split() or open(R + '/analysis/rel040_20270102/p58.txt').read().split()
base = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}; base.update(OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS='1', ENOMOTO_MIP_LOG='1')
base.update(ENOMOTO_MIP_REORDER='0', **({} if mode == 'sec' else dict(ENOMOTO_MIP_NODE_LIMIT=NL)))
W = "import sys,json,time,os\nfrom pathlib import Path\nfrom enomoto_solver import benchmark_highs as b\nm=b._read_our_model(Path(sys.argv[1]))[0]\nt=time.perf_counter(); q=m.solve(None,False,float(sys.argv[2]),None,None,1); t=time.perf_counter()-t\nprint(json.dumps(dict(status=q['status'],obj=q['objective'],bound=q.get('best_bound'),nodes=q.get('nodes'),time=t)),flush=True); os._exit(0)"
def run(p, arm):
    f = next(x for x in (f'{D}/{p}.mps', f'{D}/{p}.mps.gz') if os.path.exists(x))
    r = subprocess.run([sys.executable, '-c', W, f, str(TL)], env={**base, **({'ENOMOTO_MIP_PRUNECHK_OFF': '0'} if arm == 'off' else {})}, capture_output=True, text=True, cwd='/')
    q = json.loads(next((l for l in reversed(r.stdout.splitlines()) if l.startswith('{"status')), '{"status":"crash"}')); it = re.findall(r'lp_iters (\d+)', r.stderr + r.stdout); q['it'] = it[-1] if it else None
    return q
L = {json.loads(l)['p']: json.loads(l) for l in open(out)} if os.path.exists(out) else {}
def job(t):
    i, p = t; r = {}
    for a in (('off', 'on') if i % 2 == 0 else ('on', 'off')): r[a] = run(p, a)
    return dict(p=p, **r)
with open(out, 'a') as f, ThreadPoolExecutor(J) as ex:
    for r in ex.map(job, [(i, p) for i, p in enumerate(P) if p not in L]): L[r['p']] = r; f.write(json.dumps(r) + '\n'); f.flush()
K = ('status', 'obj', 'bound', 'nodes', 'it'); d = [p for p, r in L.items() if any(r['off'].get(k) != r['on'].get(k) for k in K)]
print(f'{len(L)} 問、道筋が違う {len(d)}:', *d)
if mode == 'sec':
    s = lambda q: q['time'] if q['status'] in ('optimal', 'infeasible') else TL
    print('(秒+10) の比 入/切 %.4f、解けた数 %d → %d' % (math.exp(sum(math.log((s(r['on']) + 10) / (s(r['off']) + 10)) for r in L.values()) / len(L)), sum(r['off']['status'] == 'optimal' for r in L.values()), sum(r['on']['status'] == 'optimal' for r in L.values())))
