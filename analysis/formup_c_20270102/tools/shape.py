import sys,collections,numpy as np
import os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
import lib
m=lib.read(sys.argv[1]); A=m['A'].tocsc(); R=A.tocsr()
n=A.shape[1]
cs=collections.Counter()
ck={}
for j in range(n):
  s,e=A.indptr[j],A.indptr[j+1]
  k=(int(m['I'][j]),m['lb'][j],m['ub'][j] if m['ub'][j]<1e20 else 'inf',round(m['c'][j],3) if m['c'][j]==0 else 'c', e-s, tuple(sorted(set(np.round(A.data[s:e],3))))[:6])
  cs[k]+=1; ck.setdefault(k,j)
for k,v in cs.most_common(25): print('col',v,k, m['cn'][ck[k]])
rs=collections.Counter(); rk={}
for i in range(A.shape[0]):
  s,e=R.indptr[i],R.indptr[i+1]
  cols=R.indices[s:e]
  ni=int(sum(m['I'][cols]))
  k=(m['rl'][i] if m['rl'][i]>-1e20 else '-inf', m['ru'][i] if m['ru'][i]<1e20 else 'inf', e-s, ni, tuple(sorted(set(np.round(R.data[s:e],3))))[:6])
  rs[k]+=1; rk.setdefault(k,i)
print(len(rs))
for k,v in rs.most_common(30): print('row',v,k,m['rn'][rk[k]])
c=m['c']; print('obj int', sum(abs(c[m['I']==1])>0), 'cont', sum(abs(c[m['I']==0])>0), 'obj vals', collections.Counter(np.round(c[c!=0],2)).most_common(8))
