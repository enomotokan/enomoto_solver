import sys
from fractions import Fraction as F
def rd(f):
    typ={};A={};b={};lo={};up={};sec=None
    for l in open(f):
        t=l.split()
        if not l.startswith(' '): sec=t[0]; continue
        if sec=='ROWS': typ[t[1]]=t[0]
        elif sec=='COLUMNS' and 'MARKER' not in l: A.setdefault(t[1],{})[t[0]]=F(float(t[2]))
        elif sec=='RHS': b[t[1]]=F(float(t[2]))
        elif sec=='BOUNDS':
            v=F(float(t[3])); 
            if t[0]=='FX': lo[t[2]]=up[t[2]]=v
            elif t[0]=='LO': lo[t[2]]=v
            elif t[0]=='UP': up[t[2]]=v
    return typ,A,b,lo,up
typ,A,b,lo,up=rd(sys.argv[1]); x={a.split('=')[0]:F(a.split('=')[1]) for a in sys.argv[2:]}
for r in typ:
    if r=='OBJ': continue
    v=sum(a*x.get(c,lo.get(c,0)) for c,a in A.get(r,{}).items())-b.get(r,0); print(r,typ[r],'左辺-右辺 %.3e'%float(v))
for c,v in x.items(): print(c,'下 %.2e 上 %.2e'%(float(v-lo.get(c,0)),float(up.get(c,v)-v)))
