"""再スタートの回ごとに、生成元が残ったか・残らない理由を数える: python3 cause.py ログ.."""
import re,sys,collections
C=collections.Counter()
for f in sys.argv[1:]:
    t=open(f,errors='replace').read(); L=t.splitlines(); seen=set()
    for l in L:
        m=re.search(r'SYMCUT: restart (\d+): (\d+) generators hold in the rows, (\d+) with the carried cuts set aside \(of (\d+); (\d+) rows made.*?parent (\d+), eliminated columns (\d+), columns (\d+), rows (\d+)',l)
        if m:
            r,a,b,c,_,p,e,co,ro=map(int,m.groups()); seen.add(r); k='1 回目' if r==1 else '2 回目以降'
            C[k,'走']+=1; C[k,'元の数']+=c; C[k,'残った数']+=b
            for n,x in (('親で外れ',p),('消した列',e),('片側の固定・列',co),('前処理の行',ro)): C[k,n]+=x
    for l in L:
        m=re.search(r'orbital fixing after the restart keeps (\d+) of (\d+)',l)
        if m: C['確かめ全体','回']+=1; C['確かめ全体','残']+=int(m[1]); C['確かめ全体','元']+=int(m[2])
    n=len(re.findall(r'orbital fixing after the restart keeps [1-9]?\d* of [1-9]',t))-len(seen); C['SYMCUT が動かない回 (木の後・オービトープ・列数の違い)','回']+=max(n,0)
for k,v in sorted(C.items()): print(*k,v)
