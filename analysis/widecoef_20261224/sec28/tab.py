import glob,re,sys,collections,json
S='/tmp/claude-0/s/690987479085/scratchpad/fa/'
def cls(l):
    m=re.match(r'seed (\d+) ours (\S+) (\S+) checked (\S+) highs (.*)',l); s,st,ob,z,h=int(m[1]),m[2],m[3],m[4],m[5]
    return s,(st if st!='optimal' else '行を破る' if z=='None' else '最適でない')
out={}
for g in ('x1','xe','x4'):
    for a in ('o0','o1','o3','n0','n1','n3'):
        D={}
        for f in glob.glob(f'{S}{g}_{a}_*.txt'):
            for l in open(f):
                if l.startswith('seed'): s,c=cls(l); D[s]=c
        out[g,a]=D; print(g,a,len(D),dict(collections.Counter(D.values())))
    for a in ('1','3'):
        print('  ',g,'既定で合い札',a,'で合わない: 直しなし',{s:c for s,c in sorted(out[g,'o'+a].items()) if s not in out[g,'o0']},'\n      直しあり',{s:c for s,c in sorted(out[g,'n'+a].items()) if s not in out[g,'n0']})
    for a in '013': print('  札',a,'直しで消えた',sorted(set(out[g,'o'+a])-set(out[g,'n'+a])),'増えた',{s:out[g,'n'+a][s] for s in set(out[g,'n'+a])-set(out[g,'o'+a])})
    print('   3 つで残る',dict(sorted(out[g,'n3'].items())))
