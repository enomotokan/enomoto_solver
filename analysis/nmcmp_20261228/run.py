import json,subprocess,time,os,sys
S='/tmp/claude-0/s/690755092843/scratchpad'; D=S+'/nm'; th=int(sys.argv[1]); tl=60; budget=float(sys.argv[2]); T0=time.time(); out=f'{D}/res_t{th}.jsonl'
done={(r['p'],r['a']) for r in map(json.loads,open(out))} if os.path.exists(out) else set(); P=S+'/venv/bin/python'
for k,(p,tier) in enumerate(json.load(open(D+'/probs.json'))):
    arms=['ours','nm','highs']; arms=arms[k%3:]+arms[:k%3]
    for a in arms:
        if (p,a) in done: continue
        if time.time()-T0>budget: sys.exit('区切り')
        f=f'{D}/mps/{p}.mps.gz'; e=dict(os.environ,OPENBLAS_NUM_THREADS='1')
        if a=='nm': c=[D+'/tgt/release/native-milp',f,'-t',str(th),'--time-limit',str(tl),'--mip-rel-gap','1e-4','--json','--sol-out',f'{D}/sol/{p}_t{th}.json']
        elif a=='ours': c=[P,D+'/w.py',a,f,str(tl),str(th)]; e.update(PYTHONPATH=S+'/pk_21',ENOMOTO_MIP_REL_GAP='1e-4')
        else: c=[P,D+'/w.py',a,f,str(tl),str(th)]; e.update(PYTHONPATH='/root/hs116')
        t=time.time()
        try: q=subprocess.run(c,capture_output=True,text=True,timeout=tl*3+60,env=e); w=time.time()-t; so=q.stdout; rc=q.returncode; er=q.stderr[-300:]
        except subprocess.TimeoutExpired: w=time.time()-t; so='';rc='killed';er=''
        try: r=json.loads(so if a=='nm' else so.strip().split('\n')[-1])
        except Exception: r=dict(raw=so[-400:])
        if a=='nm': r={k:v for k,v in r.items() if not isinstance(v,(dict,list))}
        json.dump(dict(p=p,tier=tier,a=a,th=th,wall=round(w,3),rc=rc,r=r,err=er if rc else ''),open(out,'a')); open(out,'a').write('\n')
print('全部済み')
