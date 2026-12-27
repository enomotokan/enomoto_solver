"""fuzz_tailbits の広げた形: 等式 (x == k y の形)・一般の整数 0〜3・同じ列の重なり・平行な行。末尾の桁だけ違う係数。fuzz_tail2.py 始 終 T"""
import itertools,random,sys,importlib.util
S="/tmp/claude-0/s/879952414304/scratchpad"
sp=importlib.util.spec_from_file_location("t1",S+"/r36/scripts/mip_fuzz_tailbits.py"); t1=importlib.util.module_from_spec(sp); sp.loader.exec_module(t1)
from enomoto_solver import Model
def make(seed):
    r=random.Random(seed+10**6); n=r.randint(2,6); up=[r.choice([1,1,2,3]) for _ in range(n)]
    cost=[r.randint(-6,4) for _ in range(n)]; rows=[]
    for _ in range(r.randint(1,3)):
        i,j=r.sample(range(n),2); k=r.randint(1,9); q=r.choice([1,1,1,2]); rows.append(([(i,k),(j,-k*q)],r.choice(['==','<=','>=']),0))
    x0=[r.randint(0,u) for u in up]
    for _ in range(r.randint(1,4)):
        xs=[j for j in range(n) if r.random()<0.7]
        if len(xs)<2: continue
        t=[(j,r.choice([-1,1])*r.randint(1,9)) for j in xs]; v=sum(k*x0[j] for j,k in t); s=r.choice(['<=','>=','==']); rows.append((t,s,v+(0 if r.random()<.6 else r.randint(0,4)*(1 if s=='<=' else -1 if s=='>=' else 0))))
        if r.random()<0.4: # 平行な行 (向きを変える)
            rows.append((t,'>=' if s!='>=' else '<=',v))
    fl=[([(j,t1.num(r,k)) for j,k in t],s,t1.num(r,b)) for t,s,b in rows]
    return n,up,cost,rows,fl
def main():
    a,b,th=map(int,sys.argv[1:4]); bad=[]
    for sd in range(a,b):
        n,up,c,ex,fl=make(sd); best=None
        for x in itertools.product(*[range(u+1) for u in up]):
            if all((v<=q if s=='<=' else v>=q if s=='>=' else v==q) for t,s,q in ex for v in [sum(k*x[j] for j,k in t)]):
                o=sum(p*q for p,q in zip(c,x)); best=o if best is None else min(best,o)
        m=Model(); v=[m.add_variable(int,0,u) for u in up]; m.set_objective(sum((p*q for p,q in zip(c,v)),0*v[0]))
        for t,s,q in fl:
            e=sum((k*v[j] for j,k in t),0*v[0]); m.add_constraint(e<=q if s=='<=' else e>=q if s=='>=' else e==q)
        r=m.solve(log=False,threads=th); o=r.objective if r.status=='optimal' else None
        if not((best is None and 'infeas' in r.status) or (best is not None and o is not None and abs(o-best)<1e-6)):
            bad.append(sd)
            if len(bad)<=10: print(sd,'正',best,'答',r.status,o,flush=True)
    print(f"{a}-{b} {th}T 誤り {len(bad)}")
main()
