import re,collections,sys
for tag in sys.argv[1:]:
    tot=collections.defaultdict(list)
    for q in ['']+['__q%d'%i for i in range(1,9)]:
        d=collections.defaultdict(list)
        for l in open(f'/tmp/one/{tag}.hypothyroid-k1{q}.err'):
            if l.startswith('VBTIE-DIAG') and 't_all' in l:
                t=l.split(); x=(int(t[7]),float(re.search(r't_all (\S+)',l)[1]),float(t[13])); d[t[3][6:-1]].append(x)
                if q: tot[t[3][6:-1]].append(x)
        print(tag,q,{k:f'{sum(x[0]>=40 for x in v)}/{len(v)}' for k,v in d.items()})
    print(tag,'q計',{k:'%d/%d %.0fms %.1e'%(sum(x[0]>=40 for x in v),len(v),1000*sum(x[1] for x in v)/len(v),sum(x[2] for x in v)/len(v)) for k,v in tot.items()})
