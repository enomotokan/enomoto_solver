"""turama (前処理の後): 長い集合詰めの行ごとに、行の和を 0 / 1 に固定した LP の値 (4 並列)。"""
import sys, time
from multiprocessing import Pool
from mlib import *
P=C+'b18/turama_pre.mps'
def job(t):
    i,v=t; h=load(P); g=highspy.Highs(); g.setOptionValue('output_flag',False); g.setOptionValue('threads',1); g.setOptionValue('time_limit',60.0); lp=h.getLp(); lp.integrality_=[]; g.passModel(lp); g.changeRowBounds(i,v,v); t0=time.time(); g.run(); return i,v,g.modelStatusToString(g.getModelStatus()),round(g.getInfo().objective_function_value,3),round(time.time()-t0,1)
if __name__=='__main__':
    a=arrays(load(P)); R=rows_of(a); L=[i for i,(c,v) in enumerate(R) if len(c)>300 and (v==1).all() and a['ru'][i]==1]
    with Pool(4) as p: r=p.map(job,[(i,v) for i in L for v in (0.,1.)],chunksize=1)
    D={}
    for i,v,s,z,t in r: D.setdefault(i,{})[v]=(z if s=='Optimal' else s,t)
    for i in L: c=R[i][0]; w=a['c'][c]; print(i,len(c),'目的の値',sorted(set(w[w!=0].tolist()))[:6],'=0:',D[i][0.],'=1:',D[i][1.],flush=True)
