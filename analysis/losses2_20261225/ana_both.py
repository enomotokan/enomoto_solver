"""b2 (4T・ENOMOTO_MIP_ROOTLP_BOTH_DIAG) のログから、最初の主の根の LP の ROOTLP_BOTH の行 (threads が 4 の最初の行) を拾う。
対象は jobs_b2s.json (並べ比べの 4T で解けていない問題のうち、根の LP が 1 秒以上か時刻のないもの)。
内点法 + クロスオーバーが勝つ問題について、分数の整数列の数 (二段解法 / 内点法の頂点)、二段解法に余分に要る秒、
並べ比べの 4T で解があるかを表にする。python3 ana_both.py"""
import gzip, json, glob, os
D = os.path.dirname(os.path.abspath(__file__))
T = [j[0] for j in json.load(open(f'{D}/jobs_b2s.json'))]
sbs = {}
for f in glob.glob(f'{D}/../sidebyside_20261224/res_*.jsonl'):
    for l in open(f):
        r = json.loads(l)
        if (r.get('config') or r.get('cfg')) == 'def_t4':
            sbs[r['problem']] = r['result']
st = {json.loads(l)['problem']: json.loads(l)['result'].get('status') for l in open(f'{D}/res_b2.jsonl')}


def both(p):
    f = f'{D}/logs/both_{p}_s1_t4_ours.log.gz'
    if not os.path.exists(f):
        return None
    b = None
    for l in gzip.open(f, 'rt', errors='ignore'):
        if l.startswith('ROOTLP_BOTH {'):
            d = json.loads(l[12:])
            if b is None or d['threads'] > b['threads']:
                b = d
            if d['threads'] >= 4:
                break
    return b


rows = [(p, both(p)) for p in T if p in st]
ipm = [(p, b) for p, b in rows if b and b['winner'] != 'simplex']
print(f"対象 {len(T)} 問のうち回した {len(rows)} 問、ROOTLP_BOTH の行なし {sum(1 for _, b in rows if not b)} 問、内点法が勝つ {len(ipm)} 問")
print()
print("| 問題 | 分数の整数列 (二段解法 / 内点法の頂点) | 整数列 | 二段解法の秒 | 内点法+XO の秒 | 二段解法に余分に要る秒 | 並べ比べ 4T の解 |")
print("|---|---|---|---|---|---|---|")
for p, b in sorted(ipm, key=lambda r: (r[1]['frac_s'] + 1) / (r[1]['frac_i'] + 1)):
    o = sbs.get(p, {}).get('objective')
    print(f"| {p} | {b['frac_s']} / {b['frac_i']} | {b['n_int']} | {b['t_simplex']:.1f} | {b['t_i']:.1f} | {b['t_simplex'] - b['t_i']:.1f} | {'あり' if o is not None else 'なし'} |")
print()
print("ROOTLP_BOTH の行なし:", [(p, st[p]) for p, b in rows if not b])
