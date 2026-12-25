# 割れた組の間で最初に違う LPH の行を出す
import sys,re
S='/tmp/claude-0/s/646460386404/scratchpad/pl4/'
p,a,b=sys.argv[1:4]
def rd(i):
    o=[];ctx=[];n=0
    for l in open(S+f'{p}{i}.err',errors='replace'):
        if l.startswith('LPH'): o.append((l.strip(),n)); 
        n+=1
    return o
A,B=rd(a),rd(b); print(len(A),len(B))
k=next((k for k in range(min(len(A),len(B))) if A[k][0]!=B[k][0]),None)
print('最初の違い',k)
if k is not None:
    for q in range(max(0,k-1),k+2):
        print(q,'a',A[q][0]); print(q,'b',B[q][0])
    for nm,X,i in(('a',A,a),('b',B,b)):
        L=open(S+f'{p}{i}.err',errors='replace').read().split('\n'); n=X[k][1]
        print('---',nm); print('\n'.join(x[:230] for x in L[max(0,n-60):n+3] if not x.startswith('LPH')))
