# 生成器の同じ塊 (種類, 始め, スレッド, 幅) を、0.3.8 と候補の両方で解いたものだけで比べる
import glob,re,os,collections
B='/tmp/claude-0/s/690987479085/scratchpad/bf/'
ran={'8':{},'9':{}}
for log in ['sw3','sw5','sw6','sw8']:
    for l in open(B+log+'/log.txt'):
        f=l.split()
        if len(f)<7 or f[5] not in('libR','libF','libH'): continue
        k=(f[0],int(f[2])); v='8' if f[5]=='libR' else '9'
        if f[5]=='libR' and k in ran['8'] and ran['8'][k][1]=='rc=0': continue
        ran[v][k]=(f'{B}{log}/{f[0]}_{f[5]}_{f[2]}.txt',f[6])   # libH は後に来て libF を上書き
T={}
def bad(p):
    W={};N=0;G=0
    for l in open(p):
        m=re.match(r'bad seed (\d+) truth (\S+) ours (\S+) (\S+)',l)
        if not m:
            q=re.match(r'bad (\d+) of .* leak (\d+) time ([0-9.]+)',l)
            if q: T[p]=(int(q[2]),float(q[3]))
            else: print('?',l[:90])
            continue
        s,t,st,o=m.groups()
        if st=='not_solved': N+=1; continue
        try: t=float(t);o=float(o)
        except ValueError: W[int(s)]=(t,o,st); continue
        if o<t: G+=1
        else: W[int(s)]=(t,o,st)
    return W,N,G
for kind in ['w1','n1','w4']:
    ks=sorted(k for k in ran['8'].keys()&ran['9'].keys() if k[0]==kind); c=collections.Counter(); w={'8':{},'9':{}}
    for k in ks:
        for v in '89':
            p,rc=ran[v][k]; c[v,rc]+=1; W,N,G=bad(p); w[v]|=W; c[v,'N']+=N; c[v,'G']+=G
    print(kind,'塊',len(ks),'種',len(ks)*250,dict(c)); 
    for v in '89': print('  0.3.'+v,len(w[v]),sorted(w[v]))
    print('  候補だけ',[(s,w['9'][s]) for s in w['9'] if s not in w['8']])
    if ks:
        a=[(T.get(ran['8'][k][0],(0,1500))[1],T.get(ran['9'][k][0],(0,1500))[1],k[1]) for k in ks]
        print('  秒の合計',[round(sum(x[i] for x in a)) for i in (0,1)],'leak',[sum(T.get(ran[v][k][0],(0,0))[0] for k in ks) for v in '89'])
        print('  候補が 10 秒以上長い塊',[(round(x[0]),round(x[1]),x[2]) for x in sorted(a,key=lambda x:x[0]-x[1])[:12] if x[1]-x[0]>10])
