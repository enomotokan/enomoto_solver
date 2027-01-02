from lib import *; import multi,fam
m=read('../mps/rd-rplusc-21.mps.gz'); G,K,_=multi.detect(m); F,st=multi.rows(m,G,K,mx=0); M,b=fam.mat(F,len(m['c'])); print(len(F),[ (len(f[0]),sorted({m['cn'][j] for j in f[0] if not m['I'][j]})) for f in F]); write(fam.append(m,M,b),'rd.M.mps')
