import json,glob,re,collections
ok=("optimal","infeasible"); hit=collections.defaultdict(list); tot=0; rev=collections.defaultdict(list); npair=set(); files=set()
for f in glob.glob("analysis/**/*.jsonl",recursive=True):
  G=collections.defaultdict(dict)
  try: L=open(f)
  except OSError: continue
  for l in L:
    if '"time_limit"' not in l and '"optimal"' not in l: continue
    try: r=json.loads(l)
    except Exception: continue
    if not isinstance(r,dict): continue
    res=r.get("result") if isinstance(r.get("result"),dict) else r
    p=r.get("problem"); st=res.get("status"); t=res.get("time")
    if not p or t is None or not isinstance(p,str): continue
    c=str(r.get("cfg") or r.get("tag") or r.get("arm") or "")
    th=r.get("threads"); m=re.search(r"(?:^|_)t?([14])t?$",c,re.I)
    if th not in (1,4): th=int(m[1]) if m and re.search(r"t[14]$|[14]t$",c,re.I) else None
    if th is None or "highs" in (c+str(r.get("solver"))).lower() or "scip" in c.lower(): continue
    b=re.sub(r"_?(t[14]|[14]t)$","",c,flags=re.I); tl=r.get("tl") or r.get("time_limit")
    G[(p,b,r.get("seed"),tl)][th]=(st,t)
  for k,d in G.items():
    if 1 in d and 4 in d:
      tot+=1; npair.add(k[0]); files.add(f); a,q=d[1],d[4]
      if q[0] in ok and q[1]<=10 and a[0]=="time_limit" and a[1]>=55: hit[k[0]].append((round(q[1],1),round(a[1]),k[1],k[2],f[9:]))
      if a[0] in ok and a[1]<=10 and q[0]=="time_limit" and q[1]>=55: rev[k[0]].append((round(a[1],1),round(q[1]),k[1],k[2],f[9:]))
print("組",tot,"問題",len(npair),"ファイル",len(files))
for n,h in(("4T≤10秒・1T 時間切れ",hit),("逆",rev)):
  print(n,len(h)); [print("  ",p,len(v),v[:3]) for p,v in sorted(h.items(),key=lambda x:-len(x[1]))]
