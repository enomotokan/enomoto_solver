# P58 4T の仕事 (next.md §6.15): 既定・まとめ R (8 値) は 58 問全部、値の単独の腕は 1T で道筋が変わった問題だけ。種 1・2、問題ごとに腕を続ける。jobs_r_4t_1..4.json に見込みの秒で 4 分
import collections, glob, json, subprocess, sys
sys.argv = ['x']; exec(open('mk_one.py').read().split("def w(")[0])
RR = {'ENOMOTO_MIP_NOCONST': 'eqr,gap1r,dens', **ONE['lit'], **ONE['age'], **ONE['tab'], **ONE['gap1']}
nR = next(json.loads(l)['env'] for l in open('res_r_p58.jsonl') if json.loads(l)['tag'] == 'nR'); assert nR == RR, (nR, RR)
base = {}; hit = collections.defaultdict(set)
for l in open('res_r_p58.jsonl'):
    r = json.loads(l)
    if r['tag'] == 'n0' and '__' not in r['problem']: base[r['problem']] = r['wall']
out = subprocess.run([sys.executable, 'rone_ana.py'], capture_output=True, text=True).stdout.splitlines()
for i, l in enumerate(out):
    if l.startswith('r_'): hit[l.split()[0][2:]] = set(out[i + 2].split('違う問題')[1].split())
D = {}
for f in ('res_r_p58.jsonl', 'res_r_age.jsonl'):
    for l in open(f): r = json.loads(l); D[r['problem'], r['tag']] = r['result']
hit['age'] |= {p.split('__')[0] for p, t in D if t == 'r_age' and (D[p, t]['status'] != D[p, 'n0']['status'] or D[p, t]['status'] == 'optimal' and D[p, t]['nodes'] != D[p, 'n0']['nodes'])}
for k, v in hit.items(): print(k, len(v), sorted(v))
J = []
for s in (1, 2):
    for p in base:
        a = [('f_def', {}), ('f_R', RR)] + [('f_' + k, ONE[k]) for k in ONE if p in hit[k]]
        J.append((base[p] * len(a), [[p, s, 300, t, {**e, **T4}] for t, e in a]))
tot = sum(c for c, _ in J); C = [[] for _ in range(4)]; acc = 0
for c, js in J: C[min(3, int(acc / tot * 4))] += js; acc += c
for i, js in enumerate(C, 1): json.dump(js, open(f'jobs_r_4t_{i}.json', 'w'))
print('見込み %.1f 時間' % (tot / 3600), [len(c) for c in C])
