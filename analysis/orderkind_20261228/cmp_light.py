import json,gzip,re,sys
S='/tmp/claude-0/s/531749334557/scratchpad/';D='/home/user/enomoto_solver/analysis/'
R={r['problem']:r for r in map(json.loads,open(D+'orderkind_20261228/res_conf_t1.jsonl')) if r['tag']=='kc_h'}
if sys.argv[1]=='list':
    for q,r in R.items():
        if r['result']['status'].lower()=='optimal' and r['result']['time']<13: print(q)
    sys.exit()
it=lambda t:re.findall(r'RANGECHK: dual simplex iterations.*',t)
bad=[];n=0
for l in open(S+'light.txt'):
    q,_,st,ob,nd,_t=l.split();r=R[q]['result'];n+=1
    a=it(gzip.open(f'{D}removeC_20261224/logs/kc_h_{q}_s1.log.gz','rt').read());b=it(open(f'{S}chk_{q}_h.err').read())
    if float(ob)!=r['objective'] or int(nd)!=r['nodes'] or a!=b or not a: bad.append((q,ob,r['objective'],nd,r['nodes'],a[:1],b[:1]))
print(n,'違い',bad)
