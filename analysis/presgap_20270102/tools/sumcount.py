"""count1.py の結果の集計: python sumcount.py <count.jsonl> <miplib2017-v31.solu>"""
import json,sys
sol={w[1]:float(w[2]) for w in (l.split() for l in open(sys.argv[2])) if len(w)>2 and w[0] in('=opt=','=best=')}
R=[json.loads(l) for l in open(sys.argv[1])]; F=[r['p'] for r in R if 'fail' in r]; print('問題',len(R),'時間切れ・失敗',len(F),F); print('LP が 25 秒で解けない',[r['p'] for r in R if 'lp0' in r and r['lp0'][1]!='Optimal'])
for k,nm in (('D0','1 本化 (行のクリークだけ)'),('D','1 本化 (写し・入れ替えつき)'),('B','1 本化 (f が 0-1 の和)'),('T','点の分け'),('H','しきい値'),('X','写し・入れ替えの行')):
    L=[]
    for r in R:
        s=r.get(k)
        if not s or not (s['gone'] or s.get('rows')): continue
        m,n,z=r['size']; g=None
        if 'lp' in s and s['lp'][1]==r['lp0'][1]=='Optimal' and r['p'] in sol:
            d=abs(sol[r['p']]-r['lp0'][0]); g=abs(s['lp'][0]-r['lp0'][0])/d if d>1e-6*max(1,abs(sol[r['p']])) else 0.
        L.append((r['p'],(m-s['size'][0])/m if 'size' in s else s['gone']/m,g,s.get('t'),s['gone'],s.get('rows',s.get('new'))))
    print(f"\n{nm}: 当たり {len(L)}、行が 5% 以上減る {sum(x[1]>=.05 for x in L)}、LP が隙間の 5% 以上 {sum((x[2] or 0)>=.05 for x in L)}、手間の最大 {max((x[3] or 0 for x in L),default=0)} 秒")
    for x in sorted(L,key=lambda x:-max(x[1],x[2] or 0))[:14]: print('  %-32s 行 %+.1f%% LP %s 手間 %s 捨てた %d 足した %d'%(x[0],-100*x[1],'-' if x[2] is None else '%.1f%%'%(100*x[2]),x[3],x[4],x[5]))
w=[r for r in R if r.get('swap',{}).get('new3') or r.get('swap',{}).get('sw')]; print('\n写し',sum(r['swap']['new3']>0 for r in w),'問',sum(r['swap']['new3'] for r in w),'組 / 入れ替え',sum(r['swap']['sw']>0 for r in w),'問',sum(r['swap']['sw'] for r in w),'組、手間の最大',max(r['swap']['t'] for r in w))
print('積の型 (同じ 2 列 f に 3 つ以上の係数)',[(r['p'],r['D0']['prod'],r['D0']['prodrows']) for r in R if r.get('D0',{}).get('prod')])
