"""b2 (240 問・4T・ENOMOTO_MIP_ROOTLP_BOTH_DIAG) のログから、最初の主の根の LP の ROOTLP_BOTH の行 (threads が 4 の最初の行) を拾い、
内点法 + クロスオーバーが勝つ問題と、二段解法 (双対単体法) の頂点の分数の整数列の数を内点法の頂点と比べる。python3 ana_both.py"""
import gzip, json, glob, re
rows = []
for f in sorted(glob.glob('logs/both_*_s1_t4_ours.log.gz')):
    p = re.sub(r'^both_(.*)_s1_t4_ours\.log\.gz$', r'\1', f.split('/')[-1])
    b = None
    for l in gzip.open(f, 'rt', errors='ignore'):
        if l.startswith('ROOTLP_BOTH {'):
            d = json.loads(l[12:])
            if b is None or d['threads'] > b['threads']:
                b = d
            if d['threads'] >= 4:
                break
    rows.append((p, b))
ipm = [(p, b) for p, b in rows if b and b['winner'] != 'simplex']
none = [p for p, b in rows if not b]
print(f"ログ {len(rows)} 問、ROOTLP_BOTH なし {len(none)} 問、内点法が勝つ {len(ipm)} 問")
print("| 問題 | 勝ち | 二段解法の秒 | 内点法+XO の秒 | 分数の整数列 (二段解法) | 同 (内点法の頂点) | 整数列 |")
print("|---|---|---|---|---|---|---|")
for p, b in sorted(ipm, key=lambda r: r[1]['frac_s'] - r[1]['frac_i']):
    print(f"| {p} | {b['winner']} | {b['t_simplex']:.2f} | {b['t_i']:.2f} | {b['frac_s']} | {b['frac_i']} | {b['n_int']} |")
print("ROOTLP_BOTH なし:", none)
