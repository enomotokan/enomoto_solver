import sys; sys.path.insert(0,'/home/user/enomoto_solver/analysis/presgap_20270102/tools')
from lib import *
S=sys.argv[1]; m=read(S+'/inst/neos-3216931-puriri.mps.gz')
for k in map(int,sys.argv[2].split(',')):
    h=hpre(m,k); print('切る',bin(k),stat(h)[0],'残る y',[c for c in h['cn'] if int(c[1:])>=3540].__len__(),[c for c in ('C3552','C3553','C3554','C3555') if c in h['cn']],round(lp(h)[0],1),flush=True)
