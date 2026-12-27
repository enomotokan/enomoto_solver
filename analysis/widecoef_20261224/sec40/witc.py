import sys,os,json
sys.path.insert(0,"/home/user/enomoto_solver/scripts")
import lp_fuzz_wide as W
p=W.gen(int(sys.argv[1]),True); r=W.ours(p); x=r[2]
if x is not None and len(sys.argv)>2:
    P="/home/user/enomoto_solver/analysis/widecoef_20261224/exact_fix.py"
    src=open(P).read().replace("return ('opt',float(base-o2[N]))","return PT(T,B,N,k,m,n,ix,isint,xi,lo)")
    def PT(T,B,N,k,m,n,ix,isint,xi,lo):
        y=[0]*k
        for i in range(m):
            if B[i]<k: y[B[i]]=T[i][N]
        return [float(round(xi[j])) if isint[j] else float(g["F"](lo[j])+y[ix[j]]) for j in range(n)]
    g={"__name__":"e","__file__":P,"PT":PT}; exec(src,g); z=g["exact"](p,x); x=z if isinstance(z,list) else None
print("X",json.dumps(x if x is None else [float(v) for v in x]))
