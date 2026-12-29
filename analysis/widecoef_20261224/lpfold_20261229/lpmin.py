import json,sys,os,random,highspy
from enomoto_solver import Model
S=os.environ['S']; inf=float('inf')
def ours(L,**k):
    lo,up,c,rows,l,u=L; m=Model(); x=[m.add_variable(float,a,b) for a,b in zip(lo,up)]
    m.set_objective(sum(v*y for v,y in zip(c,x)))
    for r,a,b in zip(rows,l,u):
        e=sum(v*x[j] for j,v in r)
        if a==b: m.add_constraint(e==a)
        else:
            if a>-inf: m.add_constraint(e>=a)
            if b<inf: m.add_constraint(e<=b)
    s=m.solve(log=False,**k); return s.status,s.objective
def hi(L):
    lo,up,c,rows,l,u=L; h=highspy.Highs(); h.setOptionValue('output_flag',False)
    for a,b,v in zip(lo,up,c): h.addVar(max(a,-1e30),min(b,1e30)); h.changeColCost(h.getNumCol()-1,v)
    for r,a,b in zip(rows,l,u): h.addRow(a,b,len(r),[j for j,_ in r],[v for _,v in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value
def bad(L):
    if not L[3]: return False
    try: a=ours(L)
    except Exception: return False
    b=hi(L); return a[0]=='optimal' and b[0]=='Optimal' and a[1]>b[1]+1e-3
if __name__=='__main__':
    q=json.load(open(S+'/bf/lp82519.json')); bl,bu,c,rows,l,u,_=q
    L=[[a if a>-1e9 else -inf for a in bl],[b if b<1e9 else inf for b in bu],c,rows,[-inf if a is None else a for a in l],[inf if a is None else a for a in u]]
    print(ours(L),hi(L))
    ch=True
    while ch:
        ch=False
        for i in range(len(L[3])-1,-1,-1):
            N=L[:3]+[[*v[:i],*v[i+1:]] for v in L[3:]]
            if bad(N): L=N; ch=True
        for j in range(len(L[0])):
            if L[2][j]:
                N=L[:]; N[2]=L[2][:]; N[2][j]=0.0
                if bad(N): L=N; ch=True
        for i in range(len(L[3])):
            for k in range(len(L[3][i])-1,-1,-1):
                N=L[:]; N[3]=[list(r) for r in L[3]]; del N[3][i][k]
                if N[3][i] and bad(N): L=N; ch=True
        for j in range(len(L[0])-1,-1,-1):
            if not L[2][j] and not any(j==k for r in L[3] for k,_ in r) and len(L[0])>1:
                N=[v[:j]+v[j+1:] for v in L[:3]]+[[[(k-(k>j),v) for k,v in r] for r in L[3]]]+L[4:]
                if bad(N): L=N; ch=True
        print(len(L[0]),len(L[3]),flush=True)
    print(ours(L),hi(L))
    for v in zip(*L[:3]): print('列',v)
    for v in zip(*L[4:],L[3]): print('行',v)
    json.dump(L,open(S+'/bf/lpmin.json','w'))
