#!/usr/bin/env python3
"""診断ログ (RHSUB・RHSTAT inc) の集計: 解探しごとの回数・手間・壁・止まり方・暫定解の更新。python3 agg.py logs/*.gz"""
import gzip,sys,collections
for f in sys.argv[1:]:
    a=collections.OrderedDict(); inc=collections.defaultdict(list)
    for l in gzip.open(f,'rt',errors='replace'):
        t=l.rstrip('\n').split('\t')
        if t[0]=='RHSUB' and len(t)>=8:
            d=a.setdefault(t[1],[0,0.,0.,0,collections.Counter()])
            d[0]+=1;d[1]+=float(t[3]);d[2]+=float(t[5]);d[3]+=int(t[6]);d[4][t[7]]+=1
        elif t[0].startswith('RHSTAT inc'): inc[t[1]].append((float(t[3]),float(t[2])))
    print('##',f.split('/')[-1].replace('_s1_ours.log.gz',''))
    for k,d in a.items(): print(f'  {k:24s} 回数 {d[0]:4d} 手間 {d[1]:7.1f} 壁 {d[2]:7.1f} ノード {d[3]:6d} {dict(d[4])} 更新 {len(inc.get(k,[]))}')
    for k in inc:
        if k not in a: print(f'  {k:24s} 更新 {len(inc[k])}')
    al=sorted((t,v,k) for k in inc for t,v in inc[k]); al=[x for i,x in enumerate(al)]
    s=al[::max(1,len(al)//14)]+al[-1:]
    print('  推移',' '.join(f'{t:.0f}s:{v:g}' for t,v,k in s))
