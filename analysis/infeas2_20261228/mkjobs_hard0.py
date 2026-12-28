"""README 8 節の絞り込みの組: リポジトリの根で python3 analysis/infeas2_20261228/mkjobs_hard0.py"""
import json,os,re,sys
sys.path.insert(0,'analysis/infeas2_20261228')
from hard_scan import D,C
cache=set(re.sub(r'\.mps(\.gz)?$','',f) for f in os.listdir('.miplib_cache'))
P=[]
for p in sorted(C):
    if '__' in p or re.search(r'_(p|q|hc|hx)\d',p) or p not in cache: continue
    if C[p][0]/C[p][1]<.5 or not any(a[0] is not None and a[0]<=300 for a in D[p]): continue
    P.append(p)
json.dump([[p,1,150,'hscr_1T',{'ENOMOTO_MIP_FJSTALL':'1','THREADS':'1'}] for p in P],open('analysis/infeas2_20261228/jobs_hard0.json','w'))
print(len(P),*P)
