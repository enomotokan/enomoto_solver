import sys,time,os,re
sys.argv=['x','0']; sys.path.insert(0,'scripts')
import mip_fuzz_sym_infeas as F
v=[]
for s in range(600):
    lp=F.gen(s); t=time.time(); F.ours(lp); v.append((time.time()-t,s))
v.sort(reverse=True); print(os.environ.get('ARM'),'sum %.1f'%sum(a for a,_ in v),[(round(a,2),s) for a,s in v[:6]])
