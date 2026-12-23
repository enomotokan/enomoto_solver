"""pmp.sh の出力を集計する (README 10 節): 引数の語 (例 enumerate_rows) を含むスレッドの道筋だけを数え、上 (呼ばれた側) から k 段の並びごとの割合と、
関数ごとの「道筋に現れた割合」を出す。使い方: agg.py <pmp の出力> <語> [k]"""
import sys, collections
f, key = sys.argv[1], sys.argv[2]
k = int(sys.argv[3]) if len(sys.argv) > 3 else 4
st = [l.strip().strip(';').split(';') for l in open(f) if key in l]
st = [[x.split('::')[-1] for x in s] for s in st]
n = len(st)
top = collections.Counter(' <- '.join(s[:k]) for s in st)
inc = collections.Counter(x for s in st for x in set(s))
print(f'標本 {n}')
for t, c in top.most_common(25):
    print(f'{c / max(n, 1):6.1%}  {t}')
print('--- 関数ごと (含む)')
for t, c in inc.most_common(40):
    print(f'{c / max(n, 1):6.1%}  {t}')
