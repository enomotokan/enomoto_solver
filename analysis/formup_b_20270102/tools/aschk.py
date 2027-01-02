import sys; sys.path.insert(0,'.')
from lib import *
def links(f):
    m=read(f); A=m['A'].tocsr(); d=np.diff(A.indptr); n=A.shape[1]; W=(m['c']!=0); Z=np.zeros(n,bool); Z[12141:12255]=True
    c=0
    for i in np.flatnonzero(d<=6):
        j=A.indices[A.indptr[i]:A.indptr[i+1]]; c+=bool(W[j].any() and Z[j].any())
    print(f,'行',A.shape[0],'w と z を結ぶ行',c)
for f in ('neos-4300652-rahue.as.mps','neos-4300652-rahue.cs.mps','neos-4300652-rahue.R.mps','neos-4300652-rahue.P.mps'): links(f)
