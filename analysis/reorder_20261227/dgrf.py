"""診断の数え (dg_rf): 根の LP で小数の整数の列 (ROOTFRAC) と、根の強分枝の伸び (SBDIAG) から、
1) 点の形ごとに、上位 k 本に強分枝で効いた上位 k 本がどれだけ入るか (前処理の後の列番号で、1 回の解きの中で比べる)
2) ×1・q1・q2 で、根の小数の列の顔ぶれ (費用・値の組) がどれだけ重なるか
python3 dgrf.py > dgrf.txt (ログは ../removeC_20261224/logs/dg_rf_*)"""
import gzip,re,collections,math
P=['10teams','graph20-20-1rand','hypothyroid-k1','mc11','misc07','noswot','ns1116954','qiu','rout','nw04']
K=5
def read(p):
    try: t=gzip.open(f'../removeC_20261224/logs/dg_rf_{p}_s1.log.gz','rt').read()
    except FileNotFoundError: return None
    fr={}
    for m in re.finditer(r'ROOTFRAC col (\d+) x (\S+) cost (\S+) redcost (\S+)',t):
        if int(m.group(1)) not in fr: fr[int(m.group(1))]=(float(m.group(2)),float(m.group(3)),float(m.group(4)))
    sb=[(int(a),int(b),int(c),float(d)) for a,b,c,d in re.findall(r'SBDIAG (\d+) (\d+) (\d) (\S+)',t)]
    return fr,sb
forms={'|費用|×小数':lambda x,c,r: abs(c)*min(x-math.floor(x),math.ceil(x)-x),
       '|費用|':lambda x,c,r: abs(c),
       '小数の度合い':lambda x,c,r: min(x-math.floor(x),math.ceil(x)-x)}
tot=collections.defaultdict(lambda:[0,0]); rnd=[0,0]
print(f'上位 {K} 本の当たり (木全体の強分枝での列ごとの伸びの最大 (根の小数の列に限る)、両側の積の上位 {K} 本のうち、点の上位 {K} 本に入った数)')
for p in P:
    for v in ['','__q1','__q2']:
        d=read(p+v)
        if d is None: print(p+v,'ログなし'); continue
        fr,sb=d
        if not sb or not fr: print(p+v,'小数',len(fr),'強分枝',len(sb),'(数えない)'); continue
        g=collections.defaultdict(lambda:[0.0,0.0])  # 木全体の強分枝で、列ごとの両側の伸びの最大 (根の小数の列に限る)
        for nd,j,up,gain in sb: g[j][up]=max(g[j][up],gain)
        cand=[j for j in g if j in fr]
        if len(cand)<2*K: print(p+v,'強分枝した根の小数の列',len(cand),'(少ないので数えない)'); continue
        best=set(sorted(cand,key=lambda j:-max(g[j][0],1e-6)*max(g[j][1],1e-6))[:K])
        row=[]
        for name,f in forms.items():
            top=set(sorted(cand,key=lambda j:(-f(*fr[j]),j))[:K]); h=len(top&best); tot[name][0]+=h; tot[name][1]+=K; row.append(f'{name} {h}')
        rnd[0]+=K*K/len(cand); rnd[1]+=K
        print(p+v,'小数',len(fr),'強分枝した根の小数の列',len(cand),' '.join(row),f'(でたらめなら {K*K/len(cand):.1f})')
print('合計',' '.join(f'{k} {a}/{b}' for k,(a,b) in tot.items()),f'でたらめ {rnd[0]:.1f}/{rnd[1]}')
print()
print('×1・q1・q2 の根の小数の列の顔ぶれの重なり (費用と値 (小数 4 桁) の組の多重集合、|費用|×小数の上位 20 本どうし / 全部どうし)')
for p in P:
    S={}
    for v in ['','__q1','__q2']:
        d=read(p+v)
        if d: S[v]=d[0]
    if '' not in S: continue
    def sig(fr,top=None):
        it=sorted(fr.values(),key=lambda t:-forms['|費用|×小数'](*t))
        if top: it=it[:top]
        return collections.Counter((round(c,6),round(x,4)) for x,c,r in it)
    out=[]
    for v in ['__q1','__q2']:
        if v not in S: continue
        a,b=sig(S['']),sig(S[v]); a20,b20=sig(S[''],20),sig(S[v],20)
        ov=lambda a,b: sum((a&b).values())/max(1,max(sum(a.values()),sum(b.values())))
        out.append(f'{v} 上位20 {ov(a20,b20):.2f} 全部 {ov(a,b):.2f} (本数 {len(S[""])}/{len(S[v])})')
    print(p,' | '.join(out))
