"""mip_fuzz_bigm の 1 問を解き、状態・値・秒を stderr に出す。使い方: python3 one.py 種 [x で HiGHS も]"""
import os,sys,time
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../scripts'))
import mip_fuzz_bigm as F
lp=F.gen(int(sys.argv[1])); 
if len(sys.argv)>2: print('highs',F.highs(lp)[:2],'strict',F.highs(lp,True)[:2],len(lp[0]),len(lp[4]),file=sys.stderr)
t=time.time(); r=F.ours(lp); print(r[:2],round(time.time()-t,2),file=sys.stderr)
