"""count.jsonl の表: python3 tab.py [count.jsonl]。組 (bench・p58・coll) ごとに当てはまる問題の数と、効きそうな問題の一覧"""
import json,os,sys
D=os.path.dirname(os.path.abspath(__file__)); f=sys.argv[1] if len(sys.argv)>1 else f'{D}/count.jsonl'
R={d['p']:d for d in map(json.loads,open(f))}; S=json.load(open(f'{D}/sets.json'))
ok=lambda d:'m' in d
T=[('問題',lambda d:True),('数えた',ok)]
for c in ('c2','c1'):
    T+=[(c+' 2 行以上の組',lambda d,c=c:ok(d) and d[c]['groups']>0),(c+' (a) 新しい同値',lambda d,c=c:ok(d) and d[c]['equiv']>max(d['base_equiv'],0)),(c+' 新しい固定',lambda d,c=c:ok(d) and d[c]['fix']>d['base_fix']),
        (c+' (b) 新しい衝突の組',lambda d,c=c:ok(d) and d[c]['edges']>0),(c+' (c) 強まる行',lambda d,c=c:ok(d) and d[c]['strong']>0),(c+' (c) うち整数列 3 本以上',lambda d,c=c:ok(d) and d[c]['strong3']>0),(c+' 実行不能と出た',lambda d,c=c:ok(d) and d[c]['equiv']<0)]
S['合わせて']=sorted({*sum(S.values(),[])})
print('| |'+'|'.join(S)+'|\n|---|'+'---|'*len(S))
for n,g in T: print(f'| {n} |'+'|'.join(str(sum(p in R and g(R[p]) for p in v)) for v in S.values())+'|')
print('\n数えられなかった:',[(p,d.get('err','')[:40]) for p,d in R.items() if not ok(d)])
print('\n| 問題 | 組 | 0-1 列 | 行 | 同値 (C 2 本以上/1 本、元) | 固定 (同) | 衝突の組 (同) | 強まる (同) | うち 3 本以上 (同) | 秒 |\n|---|---|---|---|---|---|---|---|---|---|')
for p,d in sorted(R.items(),key=lambda t:-(ok(t[1]) and max(t[1]['c2']['equiv'],t[1]['c1']['equiv'],0)/max(t[1]['nbin'],1)+t[1]['c2']['edges']/max(t[1]['nnz'],1)*1e-3)):
    if ok(d) and any(d[c]['equiv']!=d['base_equiv'] or d[c]['fix']!=d['base_fix'] or d[c]['edges'] or (c=='c2' and d[c]['strong']) for c in('c1','c2')):
        q=lambda k:f"{d['c2'][k]}/{d['c1'][k]}"
        print(f"| {p} | {'+'.join(s for s in('bench','p58','coll') if p in S[s])} | {d['nbin']} | {d['m']} | {q('equiv')} ({d['base_equiv']}) | {q('fix')} ({d['base_fix']}) | {q('edges')} | {q('strong')} | {q('strong3')} | {d['secs_group']+d['c1']['secs']+d['c2']['secs']:.3f} |")
