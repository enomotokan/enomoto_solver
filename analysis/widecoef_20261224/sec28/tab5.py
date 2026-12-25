"""tab.py の写し: 前の版 (n*) と小さい項の直し + NODEINF の版 (s*) の違い"""
import glob,re,collections
S='/tmp/claude-0/s/690987479085/scratchpad/fa/'
def rd(g,a):
    D={}
    for f in glob.glob(f'{S}{g}_{a}_*.txt'):
        for l in open(f):
            m=re.match(r'seed (\d+) ours (\S+) (\S+) checked (\S+)',l)
            if m: D[int(m[1])]=(m[2] if m[2]!='optimal' else '行を破る' if m[4]=='None' else '最適でない')
    return D
for g,p in (('xe',('n0','s0')),('xe',('n3','s3')),('x1',('n0','s0')),('x1',('n3','s3')),('xn',('p0','s0'))):
    if not glob.glob(f'{S}{g}_{p[1]}_*.txt'): continue
    A,B=rd(g,p[0]),rd(g,p[1])
    print(g,p,len(A),dict(collections.Counter(A.values())),'→',len(B),dict(collections.Counter(B.values())))
    print('   消えた',{s:A[s] for s in sorted(set(A)-set(B))},'\n   増えた',{s:B[s] for s in sorted(set(B)-set(A))},'\n   種類が変わった',{s:(A[s],B[s]) for s in sorted(A) if s in B and A[s]!=B[s]})
