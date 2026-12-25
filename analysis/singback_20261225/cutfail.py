# 過去のログから「カットの LP が失敗してカットを外した」回数と、失敗した LP・外した後の解き直しの秒を問題ごとに数える
import glob,gzip,re,collections,os,sys
R=collections.defaultdict(list); nf=collections.Counter()
fs=[f for d in sys.argv[1:] for f in glob.glob(d+'/**/*',recursive=True) if re.search(r'\.(log|err)(\.gz)?$',f)]
for f in fs:
    try: t=(gzip.open if f.endswith('.gz') else open)(f,'rt',errors='replace').read()
    except Exception: continue
    if 'cut round' not in t: continue
    p=re.split(r'_(ours|t\d|s\d|def|off)',os.path.basename(f))[0]; nf['log']+=1; hit=0
    for m in re.finditer(r'removed the cuts \((\w+); cut LP (\d+) iters ([\d.]+)s, re-solve (\d+) iters ([\d.]+)s, ([\d.]+)s',t):
        R[f].append((int(m[2]),float(m[3]),int(m[4]),float(m[5]),float(m[6]))); hit=1
    nf['hit']+=hit
print(nf)
A=sorted(R.items(),key=lambda x:-sum(v[3] for v in x[1]))
print('解き直しの反復 0:',sum(v[2]==0 for x in R.values() for v in x),'1-100:',sum(0<v[2]<=100 for x in R.values() for v in x),'>100:',sum(v[2]>100 for x in R.values() for v in x))
for f,v in A[:45]: print(f"{f[-95:]:95s} 回 {len(v)} 失敗LP {sum(x[0] for x in v)}it {sum(x[1] for x in v):.1f}s 解き直し {sum(x[2] for x in v)}it {sum(x[3] for x in v):.1f}s")
