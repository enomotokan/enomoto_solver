# ts の 1T の遅れを、前処理の後の問題 (大きさと根の LP の反復数) が変わった回と同じ回に分ける (README 3.2.11 節)。
# 引数なし。res_as_t1_s{1,2}.jsonl と logs_plan_as_FpGQ.tar.gz を展開した logs/logs_plan_as_FpGQ を今の場所に置いて回す
import json, re, math, sys
L='logs/logs_plan_as_FpGQ'
def info(p,s,tag):
    t=open(f'{L}/{p}_t1_s{s}_{tag}_tl60.log',errors='replace').read()
    sz=re.findall(r'presolve: rows (\d+) -> (\d+), free columns (\d+) -> (\d+), nonzeros (\d+) -> (\d+)',t)
    pe=re.findall(r'SHRINK presolve end: restart 0, t ([0-9.]+)s',t)
    it=re.search(r'root LP work: .*\((\d+) iters',t)
    return (sz[-1][1::2] if sz else None, float(pe[0]) if pe else None, it.group(1) if it else None)
R={}
for s in (1,2):
    for l in open(f'res_as_t1_s{s}.jsonl'):
        d=json.loads(l); R[(d['problem'],s,d['tag'])]=d
def T(d): r=d['result']; return min(max(r.get('time') or 60,.01),60) if r.get('status') in('optimal','infeasible') else 60
same=[];diff=[]
for (p,s,tag),d in R.items():
    if tag!='td': continue
    e=R[(p,s,'ts')]
    a=info(p,s,'td'); b=info(p,s,'ts')
    samepre = a[0]==b[0] and a[2]==b[2]
    samepath = samepre and d['result'].get('nodes')==e['result'].get('nodes')
    rat=T(e)/T(d)
    (same if samepre else diff).append((p,s,rat,T(d),T(e),a,b,samepath,d['result'].get('nodes'),e['result'].get('nodes')))
g=lambda x: math.exp(sum(math.log(v) for v in x)/len(x)) if x else float('nan')
print('presolved problem same (size+root iters):',len(same),'geo',round(g([x[2] for x in same]),3))
print('  of which same nodes:',sum(x[7] for x in same),'geo',round(g([x[2] for x in same if x[7]]),3))
print('presolved problem differs:',len(diff),'geo',round(g([x[2] for x in diff]),3))
# presolve end time ratio
pr=[(x[6][1]+.01)/(x[5][1]+.01) for x in same+diff if x[5][1] is not None and x[6][1] is not None]
print('presolve-end t ratio geo', round(g(pr),3), 'sum td', round(sum(x[5][1] or 0 for x in same+diff),1),'sum ts',round(sum(x[6][1] or 0 for x in same+diff),1))
print('-- differs, by ratio')
for x in sorted(diff,key=lambda x:-abs(math.log(x[2]))): print(x[0],x[1],round(x[2],2),round(x[3],1),round(x[4],1),x[5],x[6],x[8],x[9])
print('-- same presolved, |ratio|>1.15')
for x in sorted(same,key=lambda x:-abs(math.log(x[2]))):
    if abs(math.log(x[2]))>math.log(1.15): print(x[0],x[1],round(x[2],2),round(x[3],1),round(x[4],1),x[5][1],x[6][1],x[8],x[9])
for s in (1,2):
    xs=[x for x in same if x[1]==s and x[7]]
    ys=[x for x in xs if x[8] and x[8]>=100]
    print('seed',s,'same path',len(xs),round(g([x[2] for x in xs]),3),' nodes>=100',len(ys),round(g([x[2] for x in ys]),3),' nodes<100',round(g([x[2] for x in xs if not(x[8] and x[8]>=100)]),3))
