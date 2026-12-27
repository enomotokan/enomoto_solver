"""縮んだ問題での解探しの机上の比べ (h1・h3)。python loop.py MPS 名前 種 周の数 1 周の秒
 腕 loop: 元の問題 + 「目的 <= U」を既定の前処理に通し、縮んだ問題で FJ・FJ2・Local-MIP → 良くなった値を U にしてくり返す
 腕 flat: 縮まない問題 (loop の 1 周目と同じもの) で 周の数 × 秒 だけ Local-MIP"""
import sys,os,re,json,subprocess,time,highspy
S=os.environ.get('H3_WORK','/tmp/h3')  # 作業の置き場 (版は S/pkgh、出力は S/h3)
mps,name,seed,K,tl=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),float(sys.argv[5])
def write(U,out):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.readModel(mps); lp=h.getLp(); inf=highspy.kHighsInf
    assert lp.sense_==highspy.ObjSense.kMinimize
    c=[(j,v) for j,v in enumerate(lp.col_cost_) if v]
    if U is not None:
        b=U-lp.offset_
        if len(c)==1:
            j,v=c[0]; l,u=lp.col_lower_[j],lp.col_upper_[j]
            (h.changeColBounds(j,l,min(u,b/v)) if v>0 else h.changeColBounds(j,max(l,b/v),u))
        else: h.addRow(-inf,b+1e-9*max(1,abs(b)),len(c),[j for j,_ in c],[v for _,v in c])
    h.writeModel(out)
def run(f,sec,log):
    e=dict(os.environ,PYTHONPATH=S+'/pkgh',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED=seed,ENOMOTO_MIP_DEBUG_FJ_VS_LMIP=str(sec))
    t=time.time(); lines=[]; r=None
    p=subprocess.Popen([sys.executable,'/home/user/enomoto_solver/analysis/sumfold_20261225/bounds.py','--one',f,'600','0'],env=e,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
    with open(log,'w') as g:
        for l in p.stdout:
            g.write(l); lines.append(l)
            if l.startswith('FJVSLM:') : r=l; p.kill(); break
    p.wait(); size=[l for l in lines if 'presolve: rows' in l]
    m=re.search(r'rows \d+ -> (\d+), free columns \d+ -> (\d+), nonzeros \d+ -> (\d+)',size[-1]) if size else None
    v=lambda pat:(lambda q:None if not q or q[1]=='none' else float(q[1]))(re.search(pat,r or ''))
    return dict(fj1=v(r'fj1 found (\S+)'),fj=v(r'best (\S+) t'),lm_first=v(r'lm first (\S+)'),lm=v(r'best (\S+) least'),size=[int(x) for x in m.groups()] if m else None,wall=round(time.time()-t,1),end=(r or lines[-1])[:160] if r is None else '')
def rec(**k): print(json.dumps(dict(name=name,seed=int(seed),**k)),flush=True)
U=None
for k in range(K):
    f=f'{S}/h3/{name}.s{seed}.mps'; write(U,f); r=run(f,tl,f'{S}/h3/{name}.s{seed}.k{k}.log'); rec(arm='loop',k=k,U=U,**r)
    c=[x for x in (r['fj1'],r['fj'],r['lm']) if x is not None]
    if not c or (U is not None and min(c)>=U-1e-6*max(1,abs(U))): break
    U=min(c)
write(None,f); rec(arm='flat',k=0,U=None,**run(f,K*tl,f'{S}/h3/{name}.s{seed}.flat.log'))
