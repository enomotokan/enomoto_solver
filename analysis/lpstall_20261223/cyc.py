import re,sys,random
from collections import Counter
R=[]
for l in open(sys.argv[1],errors='replace'):
    m=re.match(r"ITERLOG it=(\d+) r=(\d+) out=(\d+) q=(\d+) (\w+) alpha=(\S+) theta=(\S+) dj=(\S+) xr=(\S+) flips=(\d+) inf=(\d+) w_r=(\S+)",l)
    if m: R.append((int(m[1]),int(m[2]),int(m[3]),int(m[4]),m[5],float(m[6]),float(m[7]),float(m[8]),float(m[9]),int(m[10]),int(m[11]),float(m[12])))
random.seed(1);H={};h=lambda j:H.setdefault(j,random.getrandbits(62))
seen={};cur=0;first=None;P=None
for k,r in enumerate(R):
    cur^=h(r[2])^h(r[3])
    if cur in seen and k-seen[cur]>2: first,P=k,k-seen[cur]; break
    seen[cur]=k
print(sys.argv[1].split('/')[-1],len(R),'最初の再訪 k',first,'周期',P)
C=R[first-P+1:first+1]; D=R[-P:]
same=all(a[1:5]==b[1:5] for a,b in zip(R[-P:],R[-2*P:-P])); print('最後の 2 周期の軸は同じ',same,'値も同じ',all(a[5:]==b[5:] for a,b in zip(R[-P:],R[-2*P:-P])))
pr=[x[6]*x[7] for x in D]; print('寄与 正 %d 負 %d 0 %d、和 %.4e 正の和 %.3e 負の和 %.3e'%(sum(v>0 for v in pr),sum(v<0 for v in pr),sum(v==0 for v in pr),sum(pr),sum(v for v in pr if v>0),sum(v for v in pr if v<0)))
print('|dj| の分布',Counter('%.0e'%abs(x[7]) for x in D).most_common(8)); print('flips 計',sum(x[9] for x in D),'flip のある反復',sum(x[9]>0 for x in D),'alpha',Counter('%.0e'%x[5] for x in D).most_common(3),'w_r',Counter('%.0f'%x[11] for x in D).most_common(4))
for x in D[:int(sys.argv[2])]: print(x)
