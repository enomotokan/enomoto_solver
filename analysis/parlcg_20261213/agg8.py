# plan8 の集計 (11 節): 解けた数・時間の比 (dq 比)・値の食い違い・最初の前処理の PRELCG の行の一致
import json,math,re,collections
R=collections.defaultdict(dict)
for l in open('res8_p58l.jsonl'):
    d=json.loads(l); R[d['problem']][d['tag']]=d
def solved(d): return d['result'].get('status') in ('optimal','infeasible')
def t(d): return min(max(d['result'].get('time') or 60,0.01),60) if solved(d) else 60
tags=['dc','dcr','dd']
print({k:sum(solved(R[p][k]) for p in R) for k in tags}, len(R))
for k in ['dcr','dd']:
  rs=[t(R[p][k])/t(R[p]['dc']) for p in R]; rs1=[t(R[p][k])/t(R[p]['dc']) for p in R if max(t(R[p][k]),t(R[p]['dc']))>1]
  f=[];
  for p in R:
    a=R[p]['dc']['result'].get('first_solution_time'); b=R[p][k]['result'].get('first_solution_time')
    if a and b: f.append(max(b,0.01)/max(a,0.01))
  g=lambda x: math.exp(sum(map(math.log,x))/len(x))
  print(k,'time',round(g(rs),3),'>1s',round(g(rs1),3),len(rs1),'first',round(g(f),3))
# mismatches
for p in R:
  objs=[R[p][k]['result'].get('objective') for k in tags if solved(R[p][k]) and R[p][k]['result']['status']=='optimal']
  if objs and max(objs)-min(objs)>1e-6*max(1,abs(objs[0])): print('MISMATCH',p,objs)
  st=[solved(R[p][k]) for k in tags]
  if len(set(st))>1: print('onlysome',p,[(k,round(t(R[p][k]),1)) for k in tags])
# big diffs dc vs dd
print('--- dc/dd big')
for p in sorted(R):
  a,b=t(R[p]['dc']),t(R[p]['dd']); c=t(R[p]['dcr'])
  if max(a,b)>2 and (a/b>1.5 or b/a>1.5): print(p,round(a,1),round(c,1),round(b,1))
# determinism: PRELCG lines before first carried
def norm(s):
  s=re.sub(r'\(?[0-9.]+s,','',s); s=re.sub(r'secs [0-9.]+','',s); return re.sub(r'front_secs [0-9.]+','',s)
def first(d):
  out=[]
  for s in d['keep']:
    if 'PRELCG' not in s or 'summary' in s: continue
    out.append(norm(s))
    if 'carried' in s: break
  return out
def allp(d): return [norm(s) for s in d['keep'] if 'PRELCG' in s]
for a,b in [('dc','dcr'),('dc','dd')]:
  n1=sum(first(R[p][a])==first(R[p][b]) for p in R); n2=sum(allp(R[p][a])==allp(R[p][b]) for p in R)
  print(a,b,'first',n1,'all',n2,len(R))
  if a=='dc': print([p for p in R if first(R[p][a])!=first(R[p][b])][:20])
# 歩調合わせの待ち (PRECHAIN C の行)
print('--- waits')
W=collections.defaultdict(list)
for p in sorted(R):
  for k in ['dc','dcr']:
    for s in R[p][k]['keep']:
      if 'PRECHAIN C' in s: W[k].append((p,s.strip()))
for k in W:
  print(k,len(W[k]))
for p,s in W['dc']: print(p,s[:200])
