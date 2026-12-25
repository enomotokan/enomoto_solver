# turns.tsv を問題ごとに 1 行にする: 1 回目の戻りの伸びと手間、全部の合計、結果の下界の良否 (tab_c.md)
import csv, collections, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
J = {}
for l in open('tab_c.md'):
    c = [x.strip() for x in l.split('|')]
    if len(c) > 11 and c[2] not in ('最適値', '---'):
        J[c[1].split()[0]] = (c[5], c[10])
D = collections.OrderedDict()
for r in csv.DictReader(open('turns.tsv'), delimiter='\t'):
    D.setdefault(r['問題'], []).append(r)
F = lambda r, k: float(r[k])
print('| 問題 | 下界 (縮み %) | 回 | 1 回目: 木の伸び % / 手間 | 1 回目: 根の値 % / 手間 | 1 回目の床 % | 全部: 木 % / 手間 | 全部: 根の値 % / 手間 | 全部の床 % | 床が初めて上がった回 |')
print('|' + '---|' * 10)
for p, v in sorted(D.items(), key=lambda t: {'良': 0, '同': 1, '悪': 2}.get(J.get(t[0], ('', ''))[1], 3)):
    s = lambda k: sum(F(r, k) for r in v); f = v[0]
    i = next((j + 1 for j, r in enumerate(v) if F(r, '床%') >= 0.001), '-')
    q, b = J.get(p, ('?', '?'))
    print(f"| {p} | {b} ({q}) | {len(v)} | {f['木%']} / {f['木の手間']} | {f['根の値%']} / {f['根の手間']} | {f['床%']} | {s('木%'):.2f} / {s('木の手間'):.0f} | {s('根の値%'):.2f} / {s('根の手間'):.1f} | {s('床%'):.2f} | {i} |")
