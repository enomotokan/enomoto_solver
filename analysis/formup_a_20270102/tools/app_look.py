from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/app1-2.pkl','rb')); A=m['A'].tocsr(); C=m['A'].tocsc(); x=np.load(f'{W}/w/app1-2.opt.npy'); r=lp(m)[2]
def sh(i): s,e=A.indptr[i:i+2]; print(m['rn'][i],' '.join(f"{v:+g}{m['cn'][j]}" for j,v in list(zip(A.indices[s:e],A.data[s:e]))[:60]),m['rl'][i],m['ru'][i])
for j in (0,1,265,266,300):
    print('列',m['cn'][j],m['c'][j],'opt',x[j],'lp',r[j],'長さ',C.indptr[j+1]-C.indptr[j]); [sh(i) for i in C.indices[C.indptr[j]:C.indptr[j+1]][:6]]
for v in ('x13600','x13566','x14584','x14588','x14589','x14590','x14591','x13617','x13351'):
    j=m['cn'].index(v); print('列',v,m['lb'][j],m['ub'][j],'opt',x[j],'lp',r[j]); [sh(i) for i in C.indices[C.indptr[j]:C.indptr[j+1]][:5]]
