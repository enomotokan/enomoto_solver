"""元の形・HiGHS の前処理の後の行の型と根の LP: python3 look.py 問題 (道は環境変数 W = 作業所)"""
from lib import *; import pickle,sys,os,gzip,time
W=os.environ['W']; p=sys.argv[1]; m=read(f'{W}/mps/{p}.mps.gz')
if m['sense']==highspy.ObjSense.kMaximize: m['c']=-m['c'];m['off']=-m['off'];m['sense']=highspy.ObjSense.kMinimize
print('元',stat(m)); kinds(m,16,7); g=hpre(m); print('HiGHS の前処理の後',stat(g)); kinds(g,16,7)
pickle.dump((m,g),open(f'{W}/w/{p}.pkl','wb')); t=time.time()
x=np.zeros(len(m['c'])); N={n:i for i,n in enumerate(m['cn'])}
for l in gzip.open(f'{W}/mps/{p}.sol.gz','rt'):
    a=l.split()
    if len(a)>=2 and a[0] in N: x[N[a[0]]]=float(a[1])
np.save(f'{W}/w/{p}.opt.npy',x); a=m['A']@x
print('最適解の目的',m['c']@x+m['off'],'破れ',max((m['rl']-a).max(),(a-m['ru']).max()))
r=lp(g,tl=60); print('前処理の後の LP',r[:2],round(time.time()-t,1)); nc=m['c']!=0; print('目的の列',nc.sum(),collections.Counter(re.sub(r'\d+','#',m['cn'][j]) for j in np.where(nc)[0]).most_common(8)); print('列の名前',collections.Counter(re.sub(r'\d+','#',c) for c in m['cn']).most_common(14)); print('行の名前',collections.Counter(re.sub(r'\d+','#',c) for c in m['rn']).most_common(14))
