import re,sys,statistics as st
S=sys.argv.pop(1)+'/'  # ログの置き場 (tree_probe.patch を当てた版で DBG_TREEPS=間隔、ENOMOTO_MIP_PSPLIT_AT=e)
for p in sys.argv[1:]:
    n=inf=cut=vio=locinf=0;g=[];gl=[];r=[];rc=[];mx=0
    for l in open(S+p+'.log'):
        if not l.startswith('TREEPS node'): continue
        v0=float(re.search(r'v0 (\S+)',l)[1]); lim=float(re.search(r'limit (\S+)',l)[1])
        G=re.search(r'glob (None|Some\(([^)]*)\))',l); L=re.search(r'loc (None|Some\(([^)]*)\))',l)
        w=[float(x) for x in re.search(r'work glob (\S+) loc (\S+) node (\S+)',l).groups()]; mx=max(mx,w[0])
        if v0>=lim-1e-9*abs(lim): done=globals().setdefault('D',{}); done[p]=done.get(p,0)+1; continue
        n+=1; r.append(w[0]/w[2]); span=lim-v0
        if G[1]=='None': inf+=1; vio+=1; g.append(1); 
        else:
            v=float(G[2]); 
            if v>=lim: cut+=1
            vio+= v>v0+1e-6*abs(v0); g.append(min(1,max(0,(v-v0)/span)) if span>0 else 0)
        if L[1]=='None' or float(L[2])>=lim: locinf+=1
    print('除いた(節のLPで刈れる)',globals().get('D',{}).get(p,0),end=' '); print(p,'標本',n,'実行不能',inf,'値で刈れる',cut,'伸びた',vio,'局所の形なら閉じる',locinf,'| 上限までの残りを縮めた割合 中央',round(st.median(g),3),'平均',round(st.mean(g),3),'| 手間/節 中央',round(st.median(r),1),'平均',round(st.mean(r),1),'最大の手間 %.1e'%mx)
