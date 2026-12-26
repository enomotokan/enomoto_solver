"""並べ替えの走りの集計: python permagg.py <結果.jsonl> [腕]。問題ごとに 既定 → 腕 の秒・双対の反復と、比 (1 秒ずらしの幾何平均 ± 2 標準誤差)"""
import json,sys,gzip,re,math,collections,statistics as st
arm=sys.argv[2] if len(sys.argv)>2 else 'tiny'
R=collections.defaultdict(lambda:collections.defaultdict(dict))
for l in open(sys.argv[1]):
    r=json.loads(l);p,k=r['problem'].rsplit('_p',1);x=r['result']
    t=gzip.open(f"logs/{r['tag']}_{r['problem']}_t{r['th']}_s{r['seed']}.log.gz",'rt').read();m=re.search(r'dual simplex iterations (\d+)',t)
    R[p][int(k)]['def' if r['tag']=='rdef' else r['tag']]=(x.get('time'),int(m[1]) if m else 0,x.get('nodes'),x['status'],x.get('objective'))
for p,v in R.items():
    print(p);L=[];I=[]
    for k,w in sorted(v.items()):
        if 'def' not in w or arm not in w:continue
        a,b=w['def'],w[arm];L.append(math.log((b[0]+1)/(a[0]+1)));I.append(math.log((b[1]+1)/(a[1]+1)))
        print(f"  p{k} 秒 {a[0]:.1f} -> {b[0]:.1f}  反復 {a[1]} -> {b[1]}  ノード {a[2]} -> {b[2]}  {a[3]}/{b[3]} {a[4]} {b[4]}")
    for n,Q in(('秒',L),('反復',I)):
        a=st.mean(Q);e=st.stdev(Q)/len(Q)**.5;print(f"  {n}の比 {math.exp(a):.3f} [{math.exp(a-2*e):.3f}, {math.exp(a+2*e):.3f}]")
