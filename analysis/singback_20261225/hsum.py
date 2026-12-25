# hsum.py <ログ…>: 解の更新、予算、根の解探しの各段 (結果と秒)、終わりの下界・解・ノード数を抜く
import sys,re,os
for f in sys.argv[1:]:
    L=open(f,errors='replace').read().split('\n'); print('==',os.path.basename(f)[:-4])
    inc=[re.sub(r'MIP: new incumbent ','',l.strip()) for l in L if 'new incumbent' in l]
    print('  解:',' / '.join(inc[:3]+(['…']+inc[-3:] if len(inc)>6 else inc[3:])))
    for l in L:
        if 'ROOTCAP h' in l: print('  ',l.strip()[:200])
    h=[]
    for l in L:
        m=re.search(r'root heuristic (.+?): (.+?) \((\d+\.\d+)s\)',l)
        if m and (float(m[3])>=0.5 or 'none' not in m[2] or 'RINS' in m[1]): h.append(f'{m[1]}={m[2][:60]} {m[3]}s')
    print('   段:','; '.join(h)); 
    for l in L:
        if re.search(r'skip',l) and re.search(r'ROOTCAP|budget',l): print('   飛ばし:',l.strip()[:160])
    p=[l for l in L if re.match(r'MIP: +\d+\.\d+s nodes',l)]
    if p: print('   末:',re.split(r' lp_iters',p[-1])[0])
