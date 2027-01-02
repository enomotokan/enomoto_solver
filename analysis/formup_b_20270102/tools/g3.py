import sys; sys.argv=['x','x']+sys.argv[1:]
SRC=open('g2.py').read(); exec(SRC.split('for tag,rr in')[0]); exec(SRC[SRC.index('nm=['):SRC.index('for u in node:')])
from multiprocessing import Pool
def f(V): t=time.time(); r=sub(set(V),6); return V,r,time.time()-t
def has(V): return sum(set(e)<=set(V) for e in E)
L3=[V for V in itertools.combinations(node,3) if has(V)>=2]; L4=[V for V in itertools.combinations(node,4) if has(V)>=4]; L5=[V for V in itertools.combinations(node,5) if has(V)>=7]
base=lp(m)[0]; t0=time.time()
with Pool(3) as P:
    acc=[]
    for tag,L in (('3点',L3),('+4点',L4),('+5点',L5)):
        t=time.time(); res=P.map(f,L,chunksize=2); acc+=[({j:1. for j,s in enumerate(cn) if s.startswith('dist[') and set(s[7:-1].split(','))<=set(V)},r[0]) for V,r,_ in res]
        q=build([a for a,_ in acc],[b-1e-6 for _,b in acc]); v2=lp(q)[0]; ax=q['A']@x
        print(tag,'部分',len(L),'未終了',sum(r[1]!='Optimal' for _,r,_ in res),'違反 %.1e'%(q['rl']-ax).max(),'LP',round(v2,1),'閉じ %.1f%%'%(100*(v2-base)/(c@x-base)),'手間 %.1f 秒・合計 %.1f'%(time.time()-t,sum(u for *_,u in res)),flush=True); write(q,f'{p}.sub{tag[-2:-1] if 0 else len(acc)}.mps')
        for V,r,_ in res[:3]: print('   ',V,'辺',has(V),r)
