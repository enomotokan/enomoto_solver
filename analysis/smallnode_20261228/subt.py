import re,collections
L='/tmp/claude-0/s/696821459100/scratchpad/sn/r60.jsonl.log/'
print('p n | ALNS sec tick | sub-MIP sec tick | ticks by kind(share) | small/large split sec/tick')
for p in ['gen-ip054','gen-ip002','pk1','mas76','mas74','mik-250-20-75-4','neos5']:
    A=[0,0];B=[0,0];n=0;K=collections.Counter();nodes=0;last=None;z=[0,0,0,0]
    for s in '123':
        for l in open(L+f'{p}.def.s{s}.t60.txt',errors='replace'):
            m=re.search(r'sub-MIP: .*?nodes (\d+), .*?([\d.]+)s, \d+ LP iterations, TICKS cpu ([\d.]+) (.*)',l)
            if m:
                last=(float(m[2]),float(m[3]),int(m[1]),m[4])
            m=re.search(r'ALNS-CP tid.*dtick ([\d.]+) \(([\d.]+)s\)',l)
            if m:
                A[0]+=float(m[2]);A[1]+=float(m[1]);n+=1
                if last:
                    B[0]+=last[0];B[1]+=last[1];nodes+=last[2]
                    w=last[3].split()
                    for i in range(0,len(w)-1,2): K[w[i]]+=float(w[i+1])
                last=None
    print(p,n,'| %.2f %.2f | %.2f %.2f | nodes %d'%(*A,*B,nodes),{k:round(v*1e-9,2) if v>1e7 else v for k,v in K.items()})
