import re,sys,glob
W={0:(0.01228,0),1:(0.006282,0),2:(0,0.01903),3:(0.006833,0.03895)}
for f in sorted(glob.glob('*.lin')):
    last={}
    for l in open(f):
        m=re.match(r'LINCLOCK: (ThreadId\(\d+\)) (.*)',l)
        if m: last[m.group(1)]=m.group(2)   # 累積なので各スレッドの最後
    wall=[0]*4;pred=[0]*4
    for v in last.values():
        for t in v.split():
            s,ns,c1,c2=map(int,t.split(':'))
            wall[s]+=ns/1000; pred[s]+=int(c1)*W[s][0]+int(c2)*W[s][1]
    r=[p/w if w else 0 for p,w in zip(pred,wall)]
    lw=(wall[0]+wall[1])/(wall[2]+wall[3]); lp=(pred[0]+pred[1])/(pred[2]+pred[3]+1e-9)
    print(f"{f:28s} thr={len(last)} wall_us="+" ".join(f"{x:9.0f}" for x in wall)+"  pred/wall="+" ".join(f"{x:.2f}" for x in r)+f"  lin/cl wall={lw:.3f} pred={lp:.3f}")
