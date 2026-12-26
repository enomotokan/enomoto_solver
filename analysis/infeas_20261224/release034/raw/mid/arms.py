# 同じ (問題, 種) の腕を無作為の順で続けて解く (4T、60 秒)。python3 arms.py 出力 型 種...
import json,os,sys,glob,subprocess,random,re
S="/tmp/claude-0/s/879952414304/scratchpad"; M=S+"/mid"; out,typ=sys.argv[1:3]; g=random.Random(5)
T={r["name"]:r for r in map(json.loads,open(M+"/true2.jsonl"))}
AR={"vE":("vE",{}),"v34":("v34",{}),"noHIDE":("v34",{"ENOMOTO_MIP_ORBHIDE":"0"}),"noROWS":("v34",{"ENOMOTO_MIP_ORBROWS":"0"})}
for s in sys.argv[3:]:
    for f in sorted(glob.glob(f"{M}/mps/{typ}_*.mps")):
        n=os.path.basename(f)[:-4]; A=list(AR); g.shuffle(A)
        for a in A:
            v,x=AR[a]; e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(x,PYTHONPATH=f"{S}/{v}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="4",ENOMOTO_T_MIP_SEED=s)
            o=M+"/arm.json"
            if os.path.exists(o): os.remove(o)
            p=subprocess.run([sys.executable,M+"/run.py","--one",f,"60","4",o],env=e,cwd="/",capture_output=True)
            r=json.load(open(o)) if os.path.exists(o) else {"status":"crash"}; r.pop("x",None); t=T[n].get("true")
            r["bad"]=bool(t is not None and r["status"]=="optimal" and r["objective"]>t+1e-6*max(1,abs(t))) or bool(t is not None and r.get("bound") is not None and r["bound"]>t+1e-6*max(1,abs(t)))
            open(out,"a").write(json.dumps(dict(name=n,seed=s,arm=a,true=t,**r))+"\n")
