"""fuzz_switch の問題を取り出し、選び方 w ごとに整数を固定した LP を有理数で解く (行の緩め e ごと)。python3 swx.py 種 [--wide]"""
import sys,itertools
sys.path[:0]=['/home/user/enomoto_solver/analysis/control30_20261228']
import fuzz_switch as fs, lpfuzz as f
class E:
    def __init__(s,d=None,k=0.0): s.d=d or {}; s.k=k
    def _c(o): return o if isinstance(o,E) else E({},float(o))
    def __add__(s,o):
        o=E._c(o); d=dict(s.d)
        for j,v in o.d.items(): d[j]=d.get(j,0.0)+v
        return E(d,s.k+o.k)
    __radd__=__add__
    def __mul__(s,a): return E({j:v*a for j,v in s.d.items()},s.k*a)
    __rmul__=__mul__
    def __neg__(s): return s*-1.0
    def __sub__(s,o): return s+(-E._c(o))
    def __rsub__(s,o): return E._c(o)+(-s)
    def __le__(s,o): return (s-o,'<')
    def __ge__(s,o): return (s-o,'>')
    def __eq__(s,o): return (s-o,'=')
    __hash__=None
class R: status='x'; objective=0.0
class M:
    last=None
    def __init__(s): s.lo=[];s.up=[];s.it=[];s.rows=[];s.l=[];s.u=[];M.last=s
    def add_variable(s,t,a,b): s.lo.append(float(a));s.up.append(float(b));s.it.append(t is int); return E({len(s.lo)-1:1.0})
    def add_constraint(s,c):
        e,k=c; h=-e.k; s.rows.append([(j,v) for j,v in e.d.items() if v]); s.l.append(h if k!='<' else -f.inf); s.u.append(h if k!='>' else f.inf)
    def set_objective(s,e): s.c=[E._c(e).d.get(j,0.0) for j in range(len(s.lo))]; s.k=E._c(e).k
    def solve(s,**k): return R
def get(sd):
    fs.Model=M; fs.ours(fs.gen(sd)); return M.last
if __name__=='__main__':
    sd=int(sys.argv[1]); m=get(sd); W=[j for j in range(len(m.lo)) if m.it[j]]; print('M',fs.gen(sd)[4],'列',len(m.lo),'行',len(m.rows),'整数',len(W),'定数',m.k)
    from fractions import Fraction as F
    for e in (0,1e-10,1e-9,1e-8,1e-7,1e-6):
        o=[]
        for w in itertools.product((0,1),repeat=len(W)):
            lo,up=list(m.lo),list(m.up)
            for j,v in zip(W,w): lo[j]=up[j]=float(v)
            if any(not(a-1e-3<=sum(v*lo[j] for j,v in r)<=b+1e-3) for r,a,b in zip(m.rows,m.l,m.u) if all(m.it[j] for j,_ in r)): continue
            q=f.exact((lo,up,m.c,m.rows,m.l,m.u),e)
            if q[1] is not None: o.append((q[1]+m.k,w))
        o.sort(); print('緩め',e,[(repr(z),''.join(map(str,w))) for z,w in o[:3]],flush=True)
