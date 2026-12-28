import json,sys,glob
def L(p): return {d['s']:d for f in sorted(glob.glob(p)) for d in map(json.loads,open(f))}
A,B=L(sys.argv[1]),L(sys.argv[2]); K=sorted(A.keys()&B.keys()); print('組',len(K),'同じ答えの状態',sum(A[k]['st']==B[k]['st'] for k in K))
a=sum(A[k]['t'] for k in K); b=sum(B[k]['t'] for k in K); print(f'秒の計 0.3.8 {a:.0f} 0.3.9 {b:.0f}  最長 {max(A[k]["t"] for k in K)} {max(B[k]["t"] for k in K)}  2秒越え {sum(A[k]["t"]>2 for k in K)} {sum(B[k]["t"]>2 for k in K)}')
print('0.3.9 が 0.2 秒以上かつ 1.5 倍以上遅い',sum(B[k]['t']-A[k]['t']>.2 and B[k]['t']>1.5*A[k]['t'] for k in K),' 逆',sum(A[k]['t']-B[k]['t']>.2 and A[k]['t']>1.5*B[k]['t'] for k in K))
for k in sorted(K,key=lambda k:A[k]['t']-B[k]['t'])[:12]: print(k,A[k]['t'],B[k]['t'],B[k]['st'])
