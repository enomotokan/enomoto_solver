# next.md §6.27: 同じ版・同じ種を 4 回続けた A/A (res_aa.jsonl)。k 回目 / 1 回目の比。n = 休みなし、z = 毎回の前に 5 秒休む
import collections, json, math, random, re
D = collections.defaultdict(dict); st = set()
for l in open('res_aa.jsonl'):
    r = json.loads(l); th, v, rd, k = re.fullmatch(r'a(\d)(\w)(\d)_(\d)', r['tag']).groups(); st.add(r['result']['status']); D[th, v, r['problem'], rd][int(k)] = r['result']['time']
print('状態', st, '組', len(D))
def show(n, L):   # L: (問題, log 比)
    g = collections.defaultdict(list)
    for p, x in L: g[p].append(x)
    w = [(sum(v), len(v)) for v in g.values()]; e = lambda q: math.exp(sum(s for s, _ in q) / sum(c for _, c in q)); rng = random.Random(1); b = sorted(e(rng.choices(w, k=len(w))) for _ in range(4000))
    return f'{n} {e(w):.4f} [{b[100]:.4f}, {b[3899]:.4f}]'
for add in (10, 0):
    print(f'== (秒 + {add})')
    for th in '14':
        for v in 'nz':
            f = lambda d, k: math.log((d[k] + add) / (d[1] + add)); X = [(q[2], d) for q, d in D.items() if q[:2] == (th, v)]
            print(f'{th}T {v}:', ' | '.join(show(f'{k} 回目', [(p, f(d, k)) for p, d in X]) for k in (2, 3, 4)), '|', show('2〜4', [(p, f(d, k)) for p, d in X for k in (2, 3, 4)]))
        print(f'  {th}T n/z の 1 回目:', show('', [(p, math.log((d[1] + add) / (D[th, 'z', p, q[3]][1] + add))) for q, d in D.items() for p in [q[2]] if q[:2] == (th, 'n')]))
print('1T の問題ごと (n、秒)', {p: [round(x, 2) for k, x in sorted(D['1', 'n', p, '1'].items())] for p in sorted({q[2] for q in D})})
print('4T の問題ごと (n、秒)', {p: [round(x, 2) for r in '12' for k, x in sorted(D['4', 'n', p, r].items())] for p in sorted({q[2] for q in D})})
