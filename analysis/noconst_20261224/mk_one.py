# 値 1 つずつの走の仕事を作る (next.md §6.4)。`python3 mk_one.py` で jobs_o_*.json、`python3 mk_one.py cs2` で csched008 の種 5・6
import json, sys
P = 'ENOMOTO_T_MIP_'
ONE = {k: {'ENOMOTO_MIP_NOCONST': k} for k in ('ropkeep', 'eqr', 'gap1r', 'dens')}
ONE['lit'] = {P + 'LIT_EXPLAIN_BUDGET': '1e9'}
ONE['age'] = {P + 'CUT_AGE_LIMIT': '4000000000', P + 'CUT_AGE_PER_ROW': '0'}
ONE['tab'] = {P + 'TAB_ROWS_BASE': '1000000000'}
A = {'ENOMOTO_MIP_NOCONST': 'ropkeep,eqr,gap1r,dens', **ONE['lit'], **ONE['age'], **ONE['tab']}
for k in ('probe', 'gap1', 'objr'): ONE[k] = {'ENOMOTO_MIP_OUTCOME_PRE': k}
B = {**A, 'ENOMOTO_MIP_OUTCOME_PRE': 'all-sub'}
T4 = {'THREADS': '4'}; NT = {'ENOMOTO_MIP_RMB5': 'wbsgcqe'}
arms = {'def': {}, 'A': A, **ONE}
def w(f, d): json.dump(d, open(f, 'w')); print(f, len(d))
if sys.argv[1:] == ['cs2']:
    R = {(r['tag'], r['seed']): r['result'] for r in map(json.loads, open('res_o_cs.jsonl'))}
    def heavy(a, s):
        b, x = R['o_def', s], R['o_' + a, s]
        return b['status'] == 'optimal' and (x['status'] != 'optimal' or (x['time'] + 10) / (b['time'] + 10) >= 1.3)
    sel = [a for a in arms if a != 'def' and all(heavy(a, s) for s in (3, 4))]
    print('線に届いた:', sel)
    w('jobs_o_cs2.json', [['csched008', s, 900, 'o_' + a, {**arms[a], **T4}] for s in (5, 6) for a in ['def'] + sel] if sel else [])
else:
    w('jobs_o_mbt.json', [['mushroom-best', s, 900, 'ot_' + a, {**e, **NT, **T4}] for s in (3, 4) for a, e in arms.items()])
    w('jobs_o_mb.json', [['mushroom-best', s, 900, 'o_' + a, {**e, **T4}] for s in (3, 4, 5, 6) for a, e in arms.items()])
    w('jobs_o_cs.json', [['csched008', s, 900, 'o_' + a, {**e, **T4}] for s in (3, 4) for a, e in arms.items()])
    w('jobs_o_q.json', [[f'{p}_q{q}', 1, 1800 if p == 'csched008' else 900, t, e] for p in ('rococoC10-001000', 'neos-1456979', 'csched008') for q in (1, 2) for t, e in (('n0', {}), ('nA', A), ('nB', B))])
