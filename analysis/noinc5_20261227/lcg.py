import gzip,glob,re,os,sys
for f in sorted(glob.glob('logs/z*_t1_*_ours.log.gz')):
    n=o=0;tot=ov=mx=0
    for l in gzip.open(f,'rt'):
        m=re.search(r'LCG for ([\d.]+) ?s \(bank ([\d.]+) ?s',l)
        if m:
            t,b=map(float,m.groups());n+=1;tot+=t
            if t>b+5:o+=1;ov+=t-b;mx=max(mx,t-b)
    if 'momentum1__q1' in f or ov>20: print(os.path.basename(f)[:-15],'呼',n,'秒%.0f'%tot,'超過5秒超',o,'計%.0f 最大%.0f'%(ov,mx))
