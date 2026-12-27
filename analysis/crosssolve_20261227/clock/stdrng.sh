# 標準ライブラリの関数の番地の範囲 (VC_STD): stdrng.sh 共有ライブラリ > 出力
nm -C --defined-only -S "$1" | python3 -c "
import sys,re
L=[]
for l in sys.stdin:
    m=re.match(r'([0-9a-f]+) ([0-9a-f]+) [tTwW] (.*)',l)
    if m and re.match(r'<?&?(mut )?(std|core|alloc)(::|\[)',m[3]): L.append((int(m[1],16),int(m[1],16)+int(m[2],16)))
for a,b in sorted(set(L)): print('%x %x'%(a,b))"
