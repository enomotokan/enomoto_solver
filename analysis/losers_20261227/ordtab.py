# ord.jsonl の数え: HiGHS の順だけを非零の多い順に変えたときの、前処理の後の列の変化。当方の最初の P が候補を残して止まったか
import json,re
R={}
for l in open('ord.jsonl'):
    r=json.loads(l);R[r['p'],r['a']]=r
P=sorted({p for p,_ in R}); print('問題',len(P),'行',len(R))
def H(r):
    m=next((re.search(r'PRES (.*?) rows (\d+) cols (\d+) int (\d+) nz (\d+) time (\S+)',l) for l in r['L'] if l.startswith('PRES')),None)
    pr=[re.search(r'probe sub 0 .*dt (\S+) probed (\d+)',l) for l in r['L']]; pr=[x for x in pr if x]
    return m and (int(m[3]),int(m[5]),float(m[6]),sum(float(x[1]) for x in pr),sum(int(x[2]) for x in pr))
def O(r):
    q=[re.search(r'PRELCG P: probing by the LCG engine: (\d+) of (\d+) binaries probed \((\d+) passes\), (\d+) fixed.*?(\d+) equiv.*\(([\d.]+)s',l) for l in r['L']]; q=[x for x in q if x]
    return [(int(x[1]),int(x[2]),int(x[4]),int(x[5]),float(x[6])) for x in q]
bad=[p for p in P if not H(R[p,'h']) or not H(R[p,'hl'])]; print('HiGHS の前処理が終わらない/読めない',[(p,R[p,'h']['rc'],R[p,'hl']['rc'],bool(H(R[p,'h'])),bool(H(R[p,'hl']))) for p in bad])
G=[p for p in P if p not in bad]; same=[p for p in G if H(R[p,'h'])[:2]==H(R[p,'hl'])[:2]]; print('残りの列・非零が同じ',len(same),'違う',len(G)-len(same))
D=[(H(R[p,'hl'])[0]/max(1,H(R[p,'h'])[0]),p) for p in G if p not in same]
for th in (1.01,1.05,1.2): print('列が',th,'倍以上 (当方の順で悪い)',sum(x>=th for x,_ in D),' 1/',th,'以下 (良い)',sum(x<=1/th for x,_ in D))
T=[p for p in P if O(R[p,'o']) and O(R[p,'o'])[0][0]<O(R[p,'o'])[0][1]]; print('当方の P あり',sum(bool(O(R[p,'o'])) for p in P),'最初の P が候補を残して止まる',len(T))
print('| 問題 | 当方 1 回目の P: 調べた/候補 固定 同値 秒 | HiGHS 列 既定→非零順 | 前処理の秒 | 調べた列 |')
for p in sorted(set(T)|{p for x,p in D if x>=1.05 or x<=1/1.05}):
    o=O(R[p,'o']); a,b=H(R[p,'h']),H(R[p,'hl'])
    print('|',p,'|',('%d/%d %d %d %.1f'%o[0]) if o else '—','|',f'{a[0]}→{b[0]} | {a[2]:.1f}→{b[2]:.1f} | {a[4]}→{b[4]} |' if a and b else '— |')
