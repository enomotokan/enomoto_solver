# 集計: python3 agg.py res_t1.jsonl 1T res_t4.jsonl 4T
# 時間比は a0/def の両方最適の組で、1 秒で下限を切った幾何平均。区間は組の再標本化 (5000 回) の 95%。
import json,sys,math,random,collections
def load(f):
    return [json.loads(l) for l in open(f)]
def agg(f,th):
    r=load(f); d={}
    for x in r:
        arm='a0' if x['cfg'].startswith('a0') else 'def'
        d[(x['problem'],x['seed'],arm)]=x
    print(f'## {th}: {len(r)} 行, commit {collections.Counter(x["commit"][:10] for x in r)}')
    crash=[x for x in r if x['result'].get('status') not in ('optimal','time_limit','infeasible')]
    print('異常状態', [(x['problem'],x['cfg'],x['result'].get('status')) for x in crash])
    over=[(x['problem'],x['cfg'],x['result']['time']) for x in r if (x['result'].get('time') or 0)>x['tl']+30]
    print('超過', over)
    probs=sorted({k[0] for k in d}); allp=[]
    for s in (1,2):
        no={'def':0,'a0':0}; ratios=[]; gb=[0,0,0]; split=[]; mism=[]
        for p in probs:
            a=d.get((p,s,'def')); b=d.get((p,s,'a0'))
            if not a or not b: continue
            ra,rb=a['result'],b['result']
            for k,v in (('def',ra),('a0',rb)):
                if v['status']=='optimal': no[k]+=1
            if ra['status']=='optimal' and rb['status']=='optimal':
                ratios.append(math.log(max(rb['time'],1)/max(ra['time'],1))); allp.append((p,s,ra['time'],rb['time']))
                if ra['objective'] is not None and rb['objective'] is not None and abs(ra['objective']-rb['objective'])>1e-6*max(1,abs(ra['objective'])): mism.append(p)
            elif ra['status']=='time_limit' and rb['status']=='time_limit':
                oa,ob=ra['objective'],rb['objective']
                if oa is None and ob is None: gb[2]+=1
                elif ob is None: gb[1]+=1
                elif oa is None: gb[0]+=1
                elif abs(oa-ob)<=1e-6*max(1,abs(oa)): gb[2]+=1
                elif ob<oa: gb[0]+=1
                else: gb[1]+=1
            elif ra['status']!=rb['status']:
                split.append((p,ra['status'],round(ra['time'],1),rb['status'],round(rb['time'],1)))
            if ra['status']=='time_limit' and rb['status']=='time_limit' and ra.get('bound') is not None:
                pass
        g=math.exp(sum(ratios)/len(ratios)) if ratios else float('nan')
        print(f'種{s}: def最適 {no["def"]} a0最適 {no["a0"]} 比 {g:.3f} ({len(ratios)}組) 時間切れ良/悪/同 {gb} 分岐 {split} 最適値食い違い {mism}')
    lr=[math.log(max(b,1)/max(a,1)) for _,_,a,b in allp]
    g=math.exp(sum(lr)/len(lr))
    random.seed(0); bs=sorted(math.exp(sum(random.choice(lr) for _ in lr)/len(lr)) for _ in range(5000))
    print(f'計: 比 {g:.3f} ({len(lr)}組) 95%区間 [{bs[125]:.3f}, {bs[4875]:.3f}]')
    allp.sort(key=lambda t: math.log(max(t[3],1)/max(t[2],1)))
    print('a0速い', [(p,s,round(a,1),round(b,1)) for p,s,a,b in allp[:5]])
    print('a0遅い', [(p,s,round(a,1),round(b,1)) for p,s,a,b in allp[-5:]])
    for p,s,a,b in allp:
        if p.startswith('neos-911970'): print('neos-911970', s, round(a,1), round(b,1))
    # 時間切れの primal gap
    for arm in ('def','a0'):
        gaps=[]
        for (p,s,ar),x in d.items():
            if ar!=arm or x['result']['status']!='time_limit': continue
            o,bd=x['result']['objective'],x['result']['bound']
            gaps.append(None if o is None or bd is None else abs(o-bd)/max(abs(o),abs(bd),1e-9))
        fin=[g for g in gaps if g is not None]
        print(arm,'時間切れ',len(gaps),'解なし',gaps.count(None),'gap幾何平均' , round(math.exp(sum(math.log(max(g,1e-4)) for g in fin)/len(fin)),4) if fin else '-')
for f,th in zip(sys.argv[1::2],sys.argv[2::2]): agg(f,th)
