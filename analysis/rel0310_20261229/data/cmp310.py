"""fz.sh の塊を 2 つの版で比べる: python3 cmp310.py fz の置き場 版A 版B [種類 ...]。両方で終わった塊 (rc=0、または誤答ありの rc=1 でまとめの行があるもの) だけを数える。
種類の分け: 誤答 = 正しい値より悪い値を最適・解があるのに実行不能など / 結論なし (not_solved・time_limit) / 漏れ = 正しい値より良い (許容の内の破れ)"""
import collections, glob, json, os, re, sys
D, A, B = sys.argv[1:4]; K = sys.argv[4:] or sorted({os.path.basename(p).rsplit('.', 1)[0] for p in glob.glob(D + '/*.' + B)})
def parse(kind, p):
    """塊 -> (rc, {種: (分け, 中身)}, 漏れの数, 秒)"""
    W = {}; rc = '?'; full = False; leak = 0; sec = 0.0
    for l in open(p, errors='replace'):
        l = l.strip()
        if l.startswith('rc='): rc = l[3:]; continue
        q = re.search(r'time ([0-9.]+)$', l); sec += float(q[1]) if q else 0
        q = re.search(r'leak (\d+)|loose (\d+) of', l); leak += int(q[1] or q[2]) if q else 0
        if rc == '?' and re.match(r'bad \d+ loose \d+ of', l): full = True
        q = re.match(r"OUT \((\d+), .*\], '(\w+)', (\S+), '正解', (.*)\)$", l)
        if q: W[int(q[1])] = ('誤答' if q[2] == 'infeasible' or q[3] != 'None' and float(q[3]) > float(q[4]) else '漏れ' if q[2] == 'optimal' else '結論なし', q[2] + ' ' + q[3] + ' 正 ' + q[4])
        m = re.match(r'(?:bad seed|BAD|seed) (\d+)\s*(.*)', l)
        if m: W[int(m[1])] = ('結論なし' if re.search('not_solved|time_limit|error', m[2]) else '誤答', m[2][:90])
        if l.startswith('結果'):
            for k, v in eval(re.search(r'\}\s*(\{.*\})$', l)[1]).items():
                for s in v: W[(k, s)] = ('誤答' if k in ('bad_inf', 'bad_val', '悪い', '偽の実行不能') else '結論なし' if k in ('other', '結論なし', '未証明') else '漏れ', k)
        if l.startswith('{'):
            d = json.loads(l)
            if d.get('kind') != 'summary' and 'seed' in d: W[d['seed']] = ('食い違い', json.dumps(d, ensure_ascii=False)[:150])
    return '0' if rc == '1' and full else rc, W, leak, sec
for k in K:
    f = {v: {os.path.basename(p): parse(k, p) for p in glob.glob(f'{D}/{k}.{v}/*.txt')} for v in (A, B)}
    ks = [c for c in f[A] if c in f[B] and f[A][c][0] == f[B][c][0] == '0']; no = {v: sorted(c for c in f[v] if f[v][c][0] != '0') for v in f}
    print(f'## {k}: 両方で終わった塊 {len(ks)}、終わらない塊 {no}')
    W = {v: {s: x for c in ks for s, x in f[v][c][1].items()} for v in f}
    for v in f: print(f'  {v}', dict(collections.Counter(x[0] for x in W[v].values())), '漏れの数え', sum(f[v][c][2] for c in ks), '秒の計', round(sum(f[v][c][3] for c in ks)))
    fx = [s for s in W[A] if s not in W[B]]; nw = [s for s in W[B] if s not in W[A]]; print('  直った', len(fx), fx[:12]); print('  新しい', len(nw), [(s, W[B][s]) for s in nw[:12]])
