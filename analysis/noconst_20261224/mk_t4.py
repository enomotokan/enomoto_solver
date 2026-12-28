# 5 値の束 T の P58 4T の仕事 (next.md §6.22): 1T の手間で既定・S と比べ、どちらとも違う問題だけ種 1・2 で既定と T を回す
import gzip, json, re
D = {}
def tk(t, p): m = re.findall(r'^MIP: TICKS (.*)', gzip.open(f"../removeC_20261224/logs/{t}_{p}_s1.log.gz", 'rt').read(), re.M); return re.sub(r'cpu \S+ ', '', m[-1]) if m else None
for f, M in (('res_r_p58.jsonl', 'n'), ('res_r_s58.jsonl', 'n'), ('res_r_t58.jsonl', 'n'), ('res_u_nl.jsonl', 'l')):
    for l in open(f):
        r = json.loads(l); p, t = r['problem'], r['tag']
        if '__' in p or t == 'nR': continue
        k = {'n0': 'def', 'nS': 'S', 'nT': 'T', 'l_def': 'def', 'l_S': 'S', 'l_T': 'T'}[t]
        if M == 'n': D.setdefault(p, {})[k] = (r['result']['status'], tk(t, p)); e = r['env'] if t == 'nT' else locals().get('e')
        elif any(v[0] != 'optimal' for v in D[p].values()): D[p]['l' + k] = (r['result']['status'], tk(t, p))
C = {'def': [], 'S': [], 'new': []}
for p, v in sorted(D.items()):
    q = 'l' if 'ldef' in v else ''; a, b, c = (v[q + k] for k in ('def', 'S', 'T'))
    if None in (a[1], b[1], c[1]): print('手間なし', p, q, a, b, c); continue
    if q and 'time_limit' in (a[0], b[0], c[0]): print('揃わない', p, a[0], b[0], c[0])
    C['def' if a[1] == c[1] else 'S' if b[1] == c[1] else 'new'].append(p)
print({k: (len(v), v if k != 'def' else '') for k, v in C.items()}); json.dump(C, open('t4_class.json', 'w'))
json.dump([[p, s, 300, t, {**x, 'THREADS': '4'}] for s in (1, 2) for p in C['new'] for t, x in (('u_def', {}), ('u_T', e))], open('jobs_u_4t.json', 'w'))
