import json,sys,re
D=[json.loads(l) for l in open(sys.argv[1])]; n=t=big=bad=badabs=0
for k,d in D:
    r=[]
    for m in d.get('mis',[]):
        z,tr,o,mag,v,net,rel=[float(a) for a in re.match(r'z (\S+) tree (\S+) orig (\S+) mag (\S+) viol (\S+) net (\S+) rel (\S+)',m).groups()]
        f='feasible true' in m; mapped=abs(tr-o)<=1e-9*max(1,mag); r.append((mapped,f,net,abs(tr-o)/max(1,mag),abs(z-tr)/max(1,mag)))
    n+=len(r); t+=sum(not a[0] for a in r); bad+=sum(not a[1] for a in r); badabs+=sum(a[2]>1e-6 for a in r)
    if r: print(' ',k,d['st'],'回',len(r),'写しもずれる',sum(not a[0] for a in r),'実行不能',sum(not a[1] for a in r),'最大の破れ %.2g 写しのずれ %.2g 見積りの差 %.2g'%(max(a[2] for a in r),max(a[3] for a in r),max(a[4] for a in r)))
print('問題',len(D),'ok',sum(d.get('ok',0) for _,d in D),'over',sum(len(d.get('over',[])) for _,d in D),'写せない',sum(d.get('unmapped',0) for _,d in D),'ずれ',n,'うち写しもずれる',t,'元で実行不能',bad,'絶対 1e-6 越え',badabs)
