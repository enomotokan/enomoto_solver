"""計測の記録 (jsonl) から、上限より前に time_limit で終わった走を拾う。上限が書いてない記録は、同じファイルの time_limit の秒の最大を上限とみなす。"""
import json,glob,sys,collections,os
rows=[];nf=0
def flat(d):
    for k in("r","res","result","ours"):
        if isinstance(d.get(k),dict): return {**d,**d[k]}
    return d
for f in glob.glob("/home/user/es_mg/analysis/*/**/*.jsonl",recursive=True):
    if os.path.getsize(f)>3e7: continue
    L=[]
    for l in open(f,errors="replace"):
        try: d=json.loads(l)
        except Exception: continue
        if not isinstance(d,dict): continue
        d=flat(d)
        if str(d.get("status")).lower() not in("time_limit","timelimit"): continue
        t=d.get("time",d.get("secs",d.get("sec",d.get("wall"))))
        if not isinstance(t,(int,float)): continue
        tl=next((d[k] for k in("time_limit","tl","limit","tlim") if isinstance(d.get(k),(int,float))),None)
        L.append((d.get("p") or d.get("problem") or d.get("name") or d.get("prob") or d.get("instance"),d.get("threads",d.get("t",d.get("th"))),d.get("seed",d.get("s")),t,tl,d.get("arm",d.get("label",d.get("a")))))
    if not L: continue
    nf+=1; m=max(x[3] for x in L)
    for p,th,s,t,tl,a in L:
        lim=tl or (m if len(L)>=5 else None)
        if lim and lim>=20 : rows.append((p,th,s,t,lim,a,f.split("analysis/")[1],tl is not None))
e=[r for r in rows if r[3]<0.9*r[4]]
print("ファイル",nf,"時間切れの走",len(rows),"上限の 9 割より前",len(e),"うち上限が明記",sum(r[7] for r in e))
c=collections.Counter(str(r[0]) for r in e); print(c.most_common(40))
c=collections.Counter(r[6] for r in e); print(c.most_common(25))
json.dump(e,open("/tmp/claude-0/s/879952414304/scratchpad/early.json","w"))
