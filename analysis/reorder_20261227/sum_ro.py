"""REORDER 札 (ro) の集計: ro_a・ro_s を同じ時間帯の ro_def と比べる。python3 sum_ro.py /home/user/ro/res_ro_t1.jsonl > sum_ro.txt
(analysis/reorder_20261227 で。ログは ../removeC_20261224/logs、基準の res は ../frac_20261226)"""
import json,math,random,gzip,re,sys
ok=lambda r: r['result']['status'] in ('optimal','Optimal')
sec=lambda r: r['result']['time'] if ok(r) else r['tl']
def load(f,tag=None):
    return {r['problem']:r for r in map(json.loads,open(f)) if r['seed']==1 and (tag is None or r['tag']==tag)}
R=sys.argv[1] if len(sys.argv)>1 else 'res_ro_t1.jsonl'
D,A,S=load(R,'ro_def'),load(R,'ro_a'),load(R,'ro_s')
B=load('../frac_20261226/res_os_t1.jsonl','os_def'); B.update(load('../frac_20261226/res_oq_t1.jsonl'))
H=load('../frac_20261226/res_hg_t1.jsonl')
ps=sorted({p.split('__')[0] for p in D}); V=['','__q1','__q2']
def ratio(pairs):
    g={}
    for a,c in pairs: g.setdefault(a['problem'].split('__')[0],[]).append(math.log((sec(c)+10)/(sec(a)+10)))
    ks=sorted(g); n=sum(len(v) for v in g.values()); rnd=random.Random(1); bs=[]
    for _ in range(10000):
        s=[x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s)/len(s)))
    bs.sort(); return f"{math.exp(sum(x for v in g.values() for x in v)/n):.3f} [{bs[249]:.3f}, {bs[9749]:.3f}] 解けた {sum(ok(a) for a,_ in pairs)}→{sum(ok(c) for _,c in pairs)}"
def log(tag,p):
    try: return gzip.open(f'../removeC_20261224/logs/{tag}_{p}_s1.log.gz','rt').read()
    except FileNotFoundError: return ''
def iters(t):
    m=re.findall(r'RANGECHK: dual simplex iterations (\d+)',t); return int(m[-1]) if m else None
for name,X in [('ro_a (いつも並べ直す)',A),('ro_s (近さで選ぶ)',S)]:
    print(name,'/ ro_def (同じ時間帯、交互)')
    for v in V: print(' ',v or '×1',ratio([(D[p+v],X[p+v]) for p in ps]))
    print('  3 通り',ratio([(D[p+v],X[p+v]) for p in ps for v in V]))
print('ro_s が元の並びを残した数・並べ直した数、元のままの組で ro_def と節点・LP 反復が同じか')
for v in V:
    kept=re_=same=both=0; diff=[]
    for p in ps:
        t=log('ro_s',p+v); m=re.search(r'MIP: REORDER s:.*?use (original|reordered)',t)
        if not m: diff.append(p+'(行なし)'); continue
        if m.group(1)=='original':
            kept+=1
            a,b=D[p+v],S[p+v]
            if ok(a) and ok(b):
                both+=1
                if a['result']['nodes']==b['result']['nodes'] and iters(log('ro_def',p+v))==iters(t): same+=1
                else: diff.append(p+v)
        else: re_+=1
    print(' ',v or '×1','元のまま',kept,'並べ直し',re_,'元のままで両方解けた',both,'節点・反復とも同じ',same,'違い',diff)
print('ro_def / 基準 (os_def ×1・oq、別の時間帯なので参考)')
for v in V: print(' ',v or '×1',ratio([(B[p+v],D[p+v]) for p in ps]))
sn=sum(1 for p in ps if ok(B[p]) and ok(D[p]) and B[p]['result']['nodes']==D[p]['result']['nodes']); bo=sum(1 for p in ps if ok(B[p]) and ok(D[p]))
print('  ×1 両方解けて節点が同じ',sn,'/',bo)
for v in ['__q1','__q2']:
    sn=sum(1 for p in ps if ok(B[p+v]) and ok(D[p+v]) and B[p+v]['result']['nodes']==D[p+v]['result']['nodes']); bo=sum(1 for p in ps if ok(B[p+v]) and ok(D[p+v]))
    print(' ',v,'両方解けて節点が同じ',sn,'/',bo)
for v in V:
    xs=[math.log(D[p+v]['result']['time']/B[p+v]['result']['time']) for p in ps if ok(B[p+v]) and ok(D[p+v]) and B[p+v]['result']['nodes']==D[p+v]['result']['nodes'] and B[p+v]['result']['time']>2]
    print(' ',v or '×1','節点が同じで 2 秒超の時間比 (幾何平均)',f"{math.exp(sum(xs)/len(xs)):.3f}" if xs else '-',len(xs),'問')
print('当方 / HiGHS (別の時間帯なので参考)')
for tag,X in [('ro_def',D),('ro_a',A),('ro_s',S)]: print(' ',tag,'3 通り',ratio([(H[p+v],X[p+v]) for p in ps for v in V]))
bad=[(t,p+v) for t,X in [('ro_a',A),('ro_s',S)] for p in ps for v in V if ok(D[p+v]) and ok(X[p+v]) and abs(D[p+v]['result']['objective']-X[p+v]['result']['objective'])>1e-6*max(1,abs(D[p+v]['result']['objective']))]
print('目的の不一致',bad)
f=lambda r: f"{r['result']['time']:.1f}" if ok(r) else 'TL'
print('問題 def ×1/q1/q2 | a | s')
for p in ps: print(p,'/'.join(f(D[p+v]) for v in V),'|','/'.join(f(A[p+v]) for v in V),'|','/'.join(f(S[p+v]) for v in V))
print('同じ札の中での並びの差 (q1/×1, q2/×1): 並びへの敏感さ')
for tag,X in [('ro_def',D),('ro_a',A),('ro_s',S)]:
    print(' ',tag,'q1/×1',ratio([(X[p],X[p+'__q1']) for p in ps]),'| q2/×1',ratio([(X[p],X[p+'__q2']) for p in ps]))
    sd=[]
    for p in ps:
        l=[math.log(sec(X[p+v])+10) for v in V]; m=sum(l)/3; sd.append(math.sqrt(sum((x-m)**2 for x in l)/2))
    print('    3 通りの log(秒+10) の標準偏差の平均',f"{sum(sd)/len(sd):.4f}")
    sn=sum(1 for p in ps for v in V[1:] if ok(X[p]) and ok(X[p+v]) and X[p]['result']['nodes']==X[p+v]['result']['nodes'])
    print('    ×1 と節点が同じ (q1・q2 の組)',sn,'/',2*len(ps))
import time
ts=[r for r in map(json.loads,open(R))]
