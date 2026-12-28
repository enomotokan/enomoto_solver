import sys, numpy as np, bdlib as b, benders as B, collections
P=b.read(f"/home/user/bdpre/{sys.argv[1]}.mps.gz"); hs,ts=B.full(P,solver="simplex"); lp=hs.getInfo().objective_function_value+P["off"]
M=B.Master(P,"std")
if len(sys.argv)>2:
    o=M.h.addRows
    M.h.setOptionValue("output_flag",True); M.h.setOptionValue("log_to_console",True)
r,tr,e=M.loop(lp,True,40)
print("LP",lp,"元の秒",round(ts,3),"親",M.obj,e,"周",r,"式",M.ncut,"捨て",sum(q.bad for q in M.subs),"秒",round(M.t+sum(q.t for q in M.subs),2))
if e!="reached":
    x,th=M.solve(); why=collections.Counter()
    for k,q in enumerate(M.subs):
        c,v=q.sep(x,th[k]); st=str(q.h.getModelStatus()).split('.')[-1]
        if c is None:
            why[st+":None"]+=1
            y=np.array(q.h.getDualRay()[-1]) if "nfeas" in st else np.array(q.h.getSolution().row_dual); p0=0. if "nfeas" in st else 1.
            if why[st+":None"]<=1 and len(y)==q.m:
                for sg in (1,-1):
                    pi=np.where(((sg*y>0)&(q.rl<=-b.INF))|((sg*y<0)&(q.ru>=b.INF)),0,sg*y); d=p0*q.c-q.YT@pi; e_=np.where(d>0,q.lo,q.up); big=np.abs(e_)>=b.INF
                    print("  ",sg,"外れ",np.abs(d[big]).max(initial=0),"pi",np.abs(pi).max(initial=0),"離れ",pi[pi!=0]@np.where(pi>0,q.rl,q.ru)[pi!=0]+d[~big]@e_[~big]-(q.XT@pi)@x)
        else: why[st+(":式" if c[2]-c[0]*th[k]-c[1]@x>1e-7*max(1,abs(c[2])) else ":離さない")]+=1; 
        if v is not None and np.isfinite(v): why["θ の遅れ計"]+=v-th[k]
    print("  ",dict(why))
