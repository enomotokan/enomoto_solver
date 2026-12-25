# 戻った回ごとの伸びと手間の表 (仕事 A の (3))。使い方: python3 turns.py <ログの置き場>... > turns.tsv
# 1 回目の A は根のカットの前の LP の値なので、1 回目の木の伸びは根のカットの後の LP の値 a から測る。
# 伸びはすべて「最適値 - 1 回目の戻りの a (根のカットの後の LP の値)」に対する % (最適値が分からなければ下界の絶対値に対する %)。
#   木     = 前の区切りからの木の下界の上がり (A -> B)
#   根の値 = 根の LP の値の上がり (a -> c)
#   床     = 戻りで全体の下界が上がった分 max(0, c - B)
import glob, gzip, os, re, sys
H = os.path.dirname(os.path.abspath(__file__))
opt = {}
for l in open(os.path.join(H, '../coll2017_20261219/raw/miplib2017-v38.solu')):
    w = l.split()
    if len(w) > 2 and w[0] in ('=opt=', '=best='):
        opt[w[1]] = float(w[2])
P = re.compile(r'ALTROOT turn (\d+): tree work (\S+) nodes (\d+) bound (\S+) -> (\S+); root work (\S+) LP (\S+) -> (\S+) -> (\S+) \(ok (\w+)\), rows (\d+) -> (\d+)')
S = re.compile(r'ALTROOT start: root cut loop work (\S+)')
print('問題\t木の番号\t回\tRc\t木の手間\tノード\t木%\t根の手間\t根の値%\t床%\t行')
for d in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(d, 'alt1_*_s1_t1.log.gz'))):
        p = os.path.basename(f)[5:-len('_s1_t1.log.gz')]; 
        if re.match(r'r\d_', p):
            continue
        seg = 0; rc = 0.0; base = None
        for l in gzip.open(f, 'rt', errors='replace'):
            m = S.search(l)
            if m:
                seg += 1; rc = float(m[1]); continue
            m = P.search(l)
            if not m:
                continue
            k, W, n, A, B, R, a, b, c = int(m[1]), *map(float, m.group(2, 3, 4, 5, 6, 7, 8, 9))
            if k == 1:
                A = min(a, B)
            if base is None:
                base = a
            o = opt.get(p); D = o - base if o is not None and o > base else max(1.0, abs(base)); q = 100 / D
            print(f'{p}\t{seg}\t{k}\t{rc:.3g}\t{W:.3g}\t{n:.0f}\t{q*(B-A):.3f}\t{R:.3g}\t{q*(c-a):.3f}\t{q*max(0,c-B):.3f}\t{m[11]}->{m[12]}')
