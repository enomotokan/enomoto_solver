import json,sys,math,random,gzip,re
th=sys.argv[1];P,B0,K0=('res_n58_t','p58off','p58need') if 'n' in sys.argv[2:] else ('res_w58_t','p58tip','p58w') if 'w' in sys.argv[2:] else ('res_p58_t','p58b0','p58keep');D=__import__('os').path.dirname(__import__('os').path.abspath(__file__))+'/'
R={}
for l in open(D+f'{P}{th}.jsonl'):
  d=json.loads(l);R.setdefault(d['problem'],{})[d['tag'].split('_')[0]]=d
rat=[];same=chg=0;sol=[0,0];bad=[]
for p,a in R.items():
  if len(a)<2: continue
  b,k=a[B0],a[K0];rb,rk=b['result'],k['result']
  t=gzip.open(D+f"logs/{k['tag']}_{p}_s1{'' if th=='1' else '_t'+th}_ours.log.gz",'rt').read()
  g=re.search(r'POLISH_KEEP: given (\d+), fell back (\d+), fixed columns kept in the basis (\d+), tight cut rows exchanged (\d+)',t)
  tb=min(rb['time'],60);tk=min(rk['time'],60);rat.append((p,math.log((tk+10)/(tb+10))))
  for i,r in enumerate((rb,rk)): sol[i]+=r['status']!='time_limit'
  same_path=rb.get('nodes')==rk.get('nodes') and rb.get('objective')==rk.get('objective') and rb['status']!='time_limit'
  if not same_path or abs(rat[-1][1])>.05: chg+=1;print(f"{p:22} {rb['status'][:7]:7} {tb:6.1f} {rk['status'][:7]:7} {tk:6.1f} nodes {rb.get('nodes')} {rk.get('nodes')} obj {rb.get('objective')} {rk.get('objective')} bd {rb.get('bound')} {rk.get('bound')} keep {g and g.groups()}")
  if rb['status']==rk['status']=='optimal' and abs(rb['objective']-rk['objective'])>1e-4*max(1,abs(rb['objective'])): bad.append(p)
v=[x for _,x in rat];m=lambda s:math.exp(sum(s)/len(s));B=sorted(m(random.choices(v,k=len(v))) for _ in range(4000))
print('n',len(v),'ratio %.3f [%.3f, %.3f]'%(m(v),B[100],B[3900]),'solved',sol,'listed',chg,'bad',bad)
