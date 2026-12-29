import re,sys
S='/tmp/claude-0/s/336656082733/scratchpad'
def n(f): return [re.sub(r"(secs|at)=\S+|\d+(\.\d+)?(e-?\d+)? ?(ms|s|%|MB|GB)\b|\d+(\.\d+)?%|t \d+\.\d+","T",l) for l in open(f)]
for p in sys.argv[1:]:
    try: a,b=n(f'{S}/cmp_{p}_0.log'),n(f'{S}/cmp_{p}_1.log')
    except OSError: continue
    D=[(i,x,y) for i,(x,y) in enumerate(zip(a,b)) if x!=y]; print(p,len(a),len(b),'違う行',len(D)); [print('  ',i,x[:230].strip(),'\n    ',y[:230].strip()) for i,x,y in D[:3]]
