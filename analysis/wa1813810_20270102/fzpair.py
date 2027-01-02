"""札の前後を同じ種で比べる fuzz: PYTHONPATH=版 python3 fzpair.py 開始の種 問題数 並べる数 出力.jsonl [スレッド数]
切 = ENOMOTO_MIP_PRUNECHK_OFF=0、入 = 札なし。種を 20 ずつ 1 プロセスで解き (wone2.py)、比べ先は lp_fuzz_wide.py の HiGHS 2 通り。
どちらかが比べ先と食い違う (相対 1e-6) か、切・入の答えが違う種だけを書く。最後に集計の行。仕分けは wclass.py (有理数) でする。続きから回れる。
FZ_LIGHT=1: 切・入の答えが違う種だけを HiGHS と比べて書く (食い違いの数は数えない)"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
R = '/home/user/enomoto_solver'; Q = R + '/scripts/lp_fuzz_wide.py'; W = R + '/analysis/midfuzz_20261225/wone2.py'
REF = "import json,sys\nQ=%r\ng={'__name__':'x','__file__':Q}; exec(compile(open(Q).read(),Q,'exec'),g)\nfor s in map(int,sys.argv[1:]):\n p=g['gen'](s,True); print(json.dumps([s,[g['highs'](p,False),g['highs'](p,True)]]))" % Q
base = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}; base.update(OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS=sys.argv[5] if len(sys.argv) > 5 else '1')
def sh(a, env): return [json.loads(l) for l in subprocess.run([sys.executable, *a], env=env, capture_output=True, text=True, cwd='/', timeout=3000).stdout.splitlines() if l.startswith(('{"', '[1', '[2', '[3'))]
def good(q, r): return q['status'] == 'optimal' and any(abs(q['obj'] - v) <= 1e-6 * (1 + abs(v)) for v in r)
def job(b):
    S = [str(s) for s in range(b, min(b + 20, s0 + N))]; no = {'status': 'crash', 'obj': None}
    off = {q['seed']: q for q in sh([W, 'wide', *S], {**base, 'ENOMOTO_MIP_PRUNECHK_OFF': '0'})}; on = {q['seed']: q for q in sh([W, 'wide', *S], base)}; ref = dict(sh(['-c', REF, *(S if not LIGHT else [str(s) for s in map(int, S) if off.get(s, no) != on.get(s, no)])], base)) if not LIGHT or off != on else {}; o = []
    for s in map(int, S):
        a, c, r = off.get(s, no), on.get(s, no), [v for v in ref.get(s, []) if v is not None]; ga, gc = good(a, r), good(c, r)
        if not LIGHT and not (ga and gc) or (a['status'], a['obj']) != (c['status'], c['obj']): o.append(dict(seed=s, off=[a['status'], a['obj']], on=[c['status'], c['obj']], refs=r, ok=[ga, gc]))
    return b, len(S), o
LIGHT = 'FZ_LIGHT' in os.environ
s0, N, J, out = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
L = [json.loads(l) for l in open(out)] if os.path.exists(out) else []; done = {l['b'] for l in L if 'b' in l}
with open(out, 'a') as f, ThreadPoolExecutor(J) as ex:
    for b, n, o in ex.map(job, [b for b in range(s0, s0 + N, 20) if b not in done]):
        L += o + [dict(b=b, n=n)]; f.write(''.join(json.dumps(x) + '\n' for x in o + [dict(b=b, n=n)])); f.flush()
E = [l for l in L if 'seed' in l]
print(json.dumps(dict(n=sum(l.get('n', 0) for l in L), off_bad=sum(not e['ok'][0] for e in E), on_bad=sum(not e['ok'][1] for e in E), off_only=[e['seed'] for e in E if e['ok'] == [False, True]], on_only=[e['seed'] for e in E if e['ok'] == [True, False]], differ=len([e for e in E if e['off'] != e['on']]))))
