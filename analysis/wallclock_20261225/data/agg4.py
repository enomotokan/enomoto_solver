import json,sys,math,random
W='/tmp/claude-0/s/287748669546/scratchpad/'
R=[json.loads(l) for f in sys.argv[1:] for l in open(W+f)]
D={(r['p'],r['arm']):r for r in R}; P=sorted({r['p'] for r in R}); A=sorted({r['arm'] for r in R}); SK={'mc11','timtab1','noswot','10teams'}
ok=lambda r:r['status'] in('optimal','infeasible')
t=lambda r:min(r['time'] or 60,60) if ok(r) else 60
print('矛盾:',[ (p,{D[p,a]['obj'] for a in A if (p,a) in D and ok(D[p,a])}) for p in P if len({round(D[p,a]['obj'] or 0,3) for a in A if (p,a) in D and ok(D[p,a])})>1])
print('状態:',{a:{s:sum(D[p,a]['status']==s for p in P if (p,a) in D) for s in {r['status'] for r in R}} for a in A})
K='ROLE_EVERY_SECS ROLE_COOL_SECS ROLE_EVERY_SHADOW ROLE_COOL_SHADOW ROLE_SHADOW_LATE ROLE_RES ROLE_ENTRY LMSLICE LMSLICE_LP LP_WALL'.split()
for a in A:
  b='d'+a[1:]
  q=[p for p in P if (p,a) in D and (p,b) in D and p.split('.')[0] not in SK]
  x=[math.log((t(D[p,a])+10)/(t(D[p,b])+10)) for p in q]
  bs=sorted(sum(random.choices(x,k=len(x)))/len(x) for _ in range(4000))
  print(a,'解けた',sum(ok(D[p,a]) for p in P if (p,a) in D),'比 %.3f [%.3f,%.3f]'%tuple(math.exp(v) for v in(sum(x)/len(x),bs[100],bs[3900])),len(q))
  for z in 'ms':
    for k in K:
      v=[D[p,a]['h'].get(z+':'+k) for p in P if (p,a) in D]; v=[u for u in v if u]
      if v: print('   ',z,k,'問',len(v),[sum(u[i] for u in v) for i in range(4)],'最大',max(u[4] for u in v))
print('影で就くはずだった問題')
for p in P:
  for a in A:
    h=D[p,a]['h'] if (p,a) in D else {}
    e=h.get('m:ROLE_EVERY_SHADOW',[0]*5);c=h.get('m:ROLE_COOL_SHADOW',[0]*5)
    if e[1] or c[1]: print(' ',p,a,'間',e[:2],'休み',c[:2],'遅れ',h.get('m:ROLE_SHADOW_LATE'),'役',h.get('m:ROLE_RES'))
print('差の大きい')
for p in P:
  v={a:round(t(D[p,a]),1) for a in A if (p,a) in D}
  if max(v.values())+10>1.25*(min(v.values())+10): print(' ',p,v)
