"""全体の LP での試し固定 (温め直し)。0-1 を 0・1 に置いた LP が実行不能か、値が上界を越えたら固定。固定が増えなくなるか秒まで繰り返す: python3 lpfull.py 元 秒 上界|- 出力|- [前処理 0/1]"""
from lib import *; import sys,time
def main(f,TL,UB,out,pre=1):
    m=read(f); 
    if m['sense']!=highspy.ObjSense.kMinimize: m['c']=-m['c'];m['off']=-m['off'];m['sense']=highspy.ObjSense.kMinimize
    g=hpre(m) if pre else m; n=len(g['c']); B=[j for j in range(n) if g['I'][j] and g['lb'][j]==0 and g['ub'][j]==1]; h=highspy.Highs(); [h.setOptionValue(k,v) for k,v in (('output_flag',False),('threads',1),('presolve','off'))]; h.passModel(toh(dict(g,I=np.zeros(n,bool)))); h.run(); z0=z=h.getInfo().objective_function_value; t0=time.time(); fx={}; its=0; rd=0; full=False
    if UB is not None: h.setOptionValue('objective_bound',UB+1e-6*abs(UB))
    while time.time()-t0<TL:
        rd+=1; k0=len(fx); bs=h.getBasis(); x=np.array(h.getSolution().col_value); full=True
        for j in B:
            if j in fx: continue
            for v in (0.,1.):
                if abs(x[j]-v)<1e-7: continue     # LP 解がすでにその値なら実行できる
                h.setBasis(bs); h.changeColBounds(j,v,v); h.run(); its+=h.getInfo().simplex_iteration_count; s=h.getModelStatus(); o=h.getInfo().objective_function_value
                bad=s==highspy.HighsModelStatus.kInfeasible or (UB is not None and (s==highspy.HighsModelStatus.kObjectiveBound or (s==highspy.HighsModelStatus.kOptimal and o>UB+1e-6*abs(UB))))
                if bad: fx[j]=1.-v; h.changeColBounds(j,1.-v,1.-v); break
                h.changeColBounds(j,0.,1.)
            if time.time()-t0>TL: full=False; break
        h.setBasis(bs); h.run(); z=h.getInfo().objective_function_value; print('巡',rd,'固定',len(fx),'/',len(B),'LP',round(z0,4),'→',round(z,4),'反復',its,'秒',round(time.time()-t0,1),'全部見た' if full else '途中',flush=True)
        if len(fx)==k0 or not full: break
    if out!='-':
        for j,v in fx.items(): g['lb'][j]=g['ub'][j]=v
        write(g,out)
    return g,fx
if __name__=='__main__': main(sys.argv[1],float(sys.argv[2]),None if sys.argv[3]=='-' else float(sys.argv[3]),sys.argv[4],int(sys.argv[5]) if len(sys.argv)>5 else 1)
