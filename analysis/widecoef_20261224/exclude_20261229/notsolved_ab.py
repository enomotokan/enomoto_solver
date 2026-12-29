import json,glob,subprocess,os,sys
B='/tmp/claude-0/s/690987479085/scratchpad/bf/'; W='/tmp/claude-0/s/690987479085/scratchpad/wtn/analysis/midfuzz_20261225/wone2.py'; N=set()
for f in glob.glob(B+'fz[UN]/*.jsonl'):
    v,k,t,_=os.path.basename(f).split('_',3)
    for l in open(f):
        if l.startswith('{'):
            r=json.loads(l)
            if r.get('status')=='not_solved': N.add((k,int(t),r['seed']))
print(len(N))
for k,t,s in sorted(N):
    o=[]
    for e in ('0','32'):
        p=subprocess.run([sys.executable,W,k,str(s)],env=dict(os.environ,ENOMOTO_T_MIP_EXCLUDE=e,ENOMOTO_MIP_THREADS=str(t),ENOMOTO_MIP_REL_GAP='1e-9'),capture_output=True,text=True,timeout=120)
        r=[json.loads(l) for l in p.stdout.split('\n') if l.startswith('{')]; o.append((r[-1]['status'],r[-1]['obj']) if r else 'x')
    print(k,f'{t}T',s,o,flush=True)
