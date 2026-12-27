"""腕ごとの 1T のログ (問題.腕.log) の道筋 (新しい解・再スタート・根の LP の行、終わりのノード数と下界) を、最初の腕と突き合わせる。引数: ログの置き場、腕の並び (カンマ区切り)"""
import re,sys,glob,os
d=sys.argv[1]; arms=sys.argv[2].split(',')
# 1T の道筋: 新しい解・再スタート・終わりの数 (時計の数字を除く) と、終わりの LP 反復・ノード
def key(p):
    o=[];end=None;it=None
    for l in open(p,errors='replace'):
        if 'TRSTAT' in l: continue
        m=re.search(r'TICKS cpu .* total .* lpit (\d+)',l)
        if m and 'sub-MIP' not in l: it=m.group(1)
        if l.startswith('{"sense'): end=re.sub(r'"time": [\d.]+, ','',l.strip())
        if 'incumbent' in l or 'restart' in l and 'OBJUB' not in l and 'ROOTRESTART2' not in l or 'root LP' in l:
            o.append(re.sub(r'\d+(\.\d+)?(e[+-]?\d+)?\s*(s\b|ms\b|%|MB|sec)','T',l.strip()))
    return o,f'lp反復 {it} '+(end or '')
names=sorted({os.path.basename(f).rsplit('.',2)[0] for f in glob.glob(d+'/*.log')})
for n in names:
    a,ea=key(f'{d}/{n}.{arms[0]}.log')
    for m in arms[1:]:
        p=f'{d}/{n}.{m}.log'
        if not os.path.exists(p): continue
        b,eb=key(p); k=next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),None)
        t=open(p,errors='replace').read()
        w='再スタートで使用' if re.search(r'restart: the solution value.*; used',t) else ''; w+=' again' if 'presolving again' in t else ''; w+=' 解' if re.search(r'OBJUB 3: .*: -?\d',t) else ''; w+=' c' if re.search('OBJUB c:.*; restart',t) else ''
        print(f'{n:24s}{m:5s} 働き[{w}] 見積もり{t.count("estimated reduction")} 終わり','同じ' if ea==eb else '違う','道筋','同じ' if k is None and len(a)==len(b) else f'違い {k}/{len(a)},{len(b)}')
        if ea!=eb: print('    ',(ea or '')[:210]);print('    ',(eb or '')[:210])
        if k is not None: print('     -',a[k][:150]);print('     +',b[k][:150])
