import json,math,sys
R={}
for f in sys.argv[1:]:
    for r in map(json.loads,open(f)):
        t={'fd0':'0','fd1u':'1','fd13_0':'0','fd13_1':'1'}.get(r['tag'])
        if t and r['problem'].startswith('30n'): R[r['problem'],r['seed'],t]=r
s=lambda r:math.log((r['result']['time'] if r['result'].get('status')=='optimal' else r['tl'])+10)
K=sorted({k[:2] for k in R if k[:2]+('0',) in R and k[:2]+('1',) in R},key=lambda k:(k[1],k[0]))
for S in (1,2,3,None):
    x=[s(R[k+('1',)])-s(R[k+('0',)]) for k in K if S in (None,k[1])]
    if len(x)<2: continue
    n=len(x);m=sum(x)/n;e=math.sqrt(sum((v-m)**2 for v in x)/(n-1)/n);t=2.306 if n<10 else 2.06
    print('種',S,n,'比 %.3f [%.3f, %.3f] 遅い %d'%(math.exp(m),math.exp(m-t*e),math.exp(m+t*e),sum(v>0 for v in x)))
for v in '01':
    a=sorted(R[k+(v,)]['result'].get('nodes') or 0 for k in K); print('ノード',v,a, 'RSS平均 %.0f MB'%(sum(R[k+(v,)]['rss_kb'] for k in K)/len(K)/1024))
