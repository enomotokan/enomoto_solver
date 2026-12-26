# 使い方: python3 w_calib_sum.py (w_calib.py の出力を固めた w_calib.txt.gz を、問題ごとの中央値にまとめる)
import gzip,re,math,collections,statistics as st
P=[re.sub(r'\.mps$','',l.strip()) for l in open('/home/user/enomoto_solver/analysis/coll2017_20261219/raw/benchmark-v2.test') if l.strip()]
import json
P=sorted(set(P)|{p[0] for p in json.load(open('/home/user/enomoto_solver/analysis/acfix_20261226/pairs_p58_t1.json'))['pairs']},key=len,reverse=True)
P=[p.replace('.mps.gz','') for p in P]
D=collections.defaultdict(list);un=0
for l in gzip.open('w_calib.txt.gz','rt'):
    m=re.match(r'(\S+)\s+Optimal\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.*)',l)
    if not m: continue
    p=next((p for p in P if p in m[1]),None)
    if not p: un+=1;continue
    D[(p,'伸び 0' if 'no root progress' in m[7] else '伸びあり')].append([float(m[i]) for i in range(2,7)])
print('問題',len(D),'名前不明の走',un)
for c in ('伸び 0','伸びあり'):
    print(c,sum(k[1]==c for k in D),'問')
    for n,i in (('now',1),('all',2),('half',3),('left',4)):
        v=[]
        for k,r in D.items():
            if k[1]!=c: continue
            q=[math.log((x[i]+.1)/(x[0]+.1)) for x in r if math.isfinite(x[i])]
            if q: v.append(st.median(q))
        if v: print(f'  {n:5} n={len(v)} 中央値 {math.exp(st.median(v)):.2f} 倍 平均の外れ {math.exp(sum(map(abs,v))/len(v)):.1f} 倍 大きすぎ3倍超 {sum(x>math.log(3) for x in v)} 小さすぎ1/3未満 {sum(x<-math.log(3) for x in v)}')
