from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/physiciansched3-3.pkl','rb')); N=m['cn']; A=m['A'].tocsr(); A.eliminate_zeros(); C=A.tocsc(); o=np.load(f'{W}/w/physiciansched3-3.opt.npy'); x=np.load(f'{W}/w/ph_ipm.npy')
def sh(i,all=0):
    s,e=A.indptr[i:i+2]; z=[(j,v) for j,v in zip(A.indices[s:e],A.data[s:e]) if all or x[j]>1e-4 or o[j]>1e-4][:22]; return f"{m['rn'][i]} n={e-s} "+' '.join(f"{v:+.4g}{N[j]}{'i' if m['I'][j] else ''}({x[j]:.3g}|{o[j]:.3g})" for j,v in z)+f" [{m['rl'][i]:g},{m['ru'][i]:g}]"
import sys
for c in sys.argv[1:]:
    j=N.index(c); print('列',c,m['lb'][j],m['ub'][j],x[j],o[j]); [print('  ',sh(r)[:900]) for r in C.indices[C.indptr[j]:C.indptr[j+1]][:9]]
