"""手 B を止める規則を記録 (tr_*.json) の上で比べる。持ち分 = 根の LP の手間 1 本分。試すたびに減り、当たりが出たら 1 本分に戻す。尽きたらやめる (比の定数は 1 だけ)。
順序: 元の順 / 深さ優先でなく浅い段から全組を 1 列ずつ / 組の当たりの率 (当たり + 1)/(手間 + 組の平均) の高い順。根の LP が良い側から離れていない列 (x = 0) を先にする版も"""
import json,glob,os
W=os.environ['W']
def run(z,order):
    T=z['T']; R=z['root']; cred=R; pos=[0]*len(T); work=hits=gain=0; G={}
    for i,t in enumerate(T): G.setdefault(t['g'],[]).append(i)
    st={g:[0,0.] for g in G}; dep={}   # 組ごとの (当たり, 手間)、当たりの出た深さ
    live=lambda i:pos[i]<len(T[i]['L'])
    while cred>0:
        C=[i for i in range(len(T)) if live(i)]
        if not C: break
        if order=='元': i=C[0]
        else:
            tot=sum(s[1] for s in st.values())/max(1,sum(s[1]>0 for s in st.values())) or 1
            def key(i):
                s=st[T[i]['g']]; u=T[i]['L'][pos[i]][1]; rate=(s[0]+1)/(s[1]+tot); return (-rate/(pos[i]+1),)+((-(T[i]['x'] or 0),) if order=='率-x' else (T[i]['x'] or 0,) if order=='率+x' else ())+(i,)
            i=min(C,key=key)
        d,w,h=T[i]['L'][pos[i]]; pos[i]+=1; work+=w; cred-=w; s=st[T[i]['g']]; s[1]+=w
        if h: hits+=1; s[0]+=1; cred=R; pos[i]=9; gain+=T[i]['c']
    return hits,work/R
if __name__=='__main__':
    for f in sorted(glob.glob(f'{W}/w/tr_*.json')):
        z=json.load(open(f)); tot=sum(bool(t['L'] and t['L'][-1][2]) for t in z['T']); print(f"{z['p']:24s} 列 {z['n']} 見た {len(z['T'])} 固定の全部 {tot} 手間の全部 {sum(w for t in z['T'] for _,w,_ in t['L'])/z['root']:.2f} | "+' | '.join(f'{o}: {a} 本 {b:.2f}' for o in('元','率','率+x','率-x') for a,b in [run(z,o)]))
