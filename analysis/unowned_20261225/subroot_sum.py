"""subroot.py の出力 (sub.tsv) を問題ごとにまとめる。python3 subroot_sum.py <sub.tsv のある場所>"""
import os,re,statistics as st,collections,sys
S=sys.argv[1]
N=sorted({re.sub(r'\.mps(\.gz)?$','',f) for f in os.listdir('/home/user/enomoto_solver/.miplib_cache')},key=len,reverse=True)
R=collections.defaultdict(list)
un=0
for l in open(S+'/sub.tsv'):
    d,f,n,s,k,ks,e=l.rstrip('\n').split('\t');n=int(n);k=int(k);s,ks,e=float(s),float(ks),float(e)
    if e<=0: un+=1;continue
    p=next((x for x in N if re.search(r'(^|_)'+re.escape(x)+r'(_|$|-hph)',f) or f==x),None)
    if not p: p=next((q for q in ('loopha13','neos-4260495-otere','neos-5178119-nalagi','thor50dday','thorrep','singrep') if q in f),'?'+f)
    if p=='thorrep': p='thor50dday'
    if p=='singrep': p='dano3_3'
    t4=bool(re.search(r't4',f))
    R[(p,4 if t4 else 1)].append((n,s,k,ks,e,d,f))
print('unended',un,'problems',len({p for p,_ in R}))
out=[]
for (p,t),v in R.items():
    sh=[x[3]/x[4] for x in v]
    out.append((st.median(sh),p,t,len(v),st.median(x[2]/x[0] for x in v),st.median(x[3] for x in v),max(x[3] for x in v),st.median(x[1]/x[4] for x in v),st.median(x[4] for x in v),{x[5].split('_')[0] for x in v}))
out.sort(reverse=True)
for o in out[:34]: print('%-32s t%d runs %3d share %.3f fail-frac %.2f med %.1fs max %.1fs allsub %.3f run %.0fs %s'%(o[1][:32],o[2],o[3],o[0],o[4],o[5],o[6],o[7],o[8],','.join(sorted(o[9]))))
for t in (1,4):
    q=[o for o in out if o[2]==t]; print(t,'n',len(q),'share>=5%',sum(o[0]>=.05 for o in q),'>=2%',sum(o[0]>=.02 for o in q))
